"""Poll a local ZIP drop folder and import TIFF batches into the marked fixture."""

import hashlib
import os
import shutil
import stat
import zlib
from lzma import LZMAError
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from time import sleep, time_ns
from zipfile import BadZipFile, ZipFile

from datavalidation_app.legacy import LegacyWorkspace
from datavalidation_app.store import WorkflowError


MAX_ARCHIVE_BYTES = 2 * 1024**3
MAX_TIFFS = 2048
COPY_CHUNK = 1024**2


class InvalidArchive(WorkflowError):
    """An unchanged copy of this ZIP cannot be imported."""


def signature(path):
    if path.is_symlink() or path.is_junction():
        return None
    state = path.stat()
    if stat.S_ISREG(state.st_mode):
        return state.st_size, state.st_mtime_ns, state.st_ctime_ns, state.st_ino
    return None


def extract_tiffs(snapshot, staging):
    try:
        with ZipFile(snapshot) as archive:
            members = []
            seen = set()
            for entry in archive.infolist():
                name = PurePosixPath(entry.filename.replace('\\', '/'))
                if entry.is_dir() or name.suffix.lower() not in ('.tif', '.tiff'):
                    continue
                key = name.as_posix().casefold()
                if (name.is_absolute() or '..' in name.parts or ':' in name.as_posix()
                        or key in seen or entry.flag_bits & 1
                        or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)):
                    raise InvalidArchive('ZIP contains a linked, encrypted, unsafe or duplicate TIFF entry.')
                seen.add(key)
                members.append((key, entry))
            if not members:
                raise InvalidArchive('ZIP contains no TIFF files.')
            if len(members) > MAX_TIFFS or sum(entry.file_size for _, entry in members) > MAX_ARCHIVE_BYTES:
                raise InvalidArchive('ZIP exceeds the TIFF count or expanded-size limit.')
            scans = []
            for index, (_, entry) in enumerate(sorted(members), start=1):
                # Archive names describe order only. They never become filesystem paths.
                destination = staging / f'{index:05d}.tif'
                with archive.open(entry) as source, destination.open('xb') as output:
                    shutil.copyfileobj(source, output, COPY_CHUNK)
                scans.append(destination)
            return scans
    except (BadZipFile, EOFError, NotImplementedError, LZMAError, zlib.error) as error:
        raise InvalidArchive('ZIP is incomplete, corrupt, or uses unsupported compression.') from error


def import_archive(path, expected, observation):
    length = expected[0]
    if length > MAX_ARCHIVE_BYTES:
        raise InvalidArchive('ZIP exceeds the archive-size limit.')
    with TemporaryDirectory(prefix='optimo-zip-') as directory:
        staging = Path(directory)
        snapshot = staging / 'archive.zip'
        with path.open('rb') as source, snapshot.open('xb') as output:
            remaining = length
            while remaining:
                chunk = source.read(min(COPY_CHUNK, remaining))
                if not chunk:
                    return None
                output.write(chunk)
                remaining -= len(chunk)
            if source.read(1):
                return None
        if signature(path) != expected:
            return None
        with snapshot.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        scans = extract_tiffs(snapshot, staging)
        return LegacyWorkspace.import_tiff_files(scans, archive_sha256=digest, archive_observation=observation)


def watch_zip_folder(folder):
    folder = Path(folder)
    if folder.is_symlink() or folder.is_junction() or not folder.is_dir():
        raise WorkflowError('Choose an existing local ZIP drop folder.')
    folder = folder.resolve()
    fixture = LegacyWorkspace(None)
    observed = {}
    handled = {}
    errors = {}
    print('Watching for ZIP archives. Press Ctrl+C to stop.', flush=True)
    while True:
        try:
            archives = sorted(path for path in folder.iterdir() if path.suffix.lower() == '.zip')
        except OSError as error:
            raise WorkflowError('The ZIP drop folder is unavailable.') from error
        current = {}
        for archive in archives:
            try:
                state = signature(archive)
            except OSError:
                continue
            if state is None:
                continue
            prior = observed.get(archive)
            if prior is None or prior[0] != state:
                observation = {
                    'key': hashlib.sha256(os.path.normcase(str(archive)).encode('utf-8')).hexdigest(),
                    'version': hashlib.sha256(repr(state).encode('ascii')).hexdigest(),
                    'name': archive.name, 'observed_at': time_ns(),
                }
                try:
                    fixture.request('record-zip-intake', archive=observation, state='Waiting', detail='')
                except WorkflowError as error:
                    message = str(error)
                    if errors.get(archive) != (state, message):
                        print(f'Waiting to register {archive.name}: {message}', flush=True)
                        errors[archive] = (state, message)
                else:
                    current[archive] = state, observation
                    errors.pop(archive, None)
                continue
            current[archive] = prior
            if handled.get(archive) == state:
                continue
            observation = prior[1]
            try:
                workspace = import_archive(archive, state, observation)
            except (OSError, WorkflowError) as error:
                message = str(error) if isinstance(error, WorkflowError) else 'The ZIP could not be read.'
                if errors.get(archive) == (state, message):
                    continue
                try:
                    fixture.request('record-zip-intake', archive=observation, state='Failed', detail=message)
                except WorkflowError:
                    print(f'Waiting to record the failure for {archive.name}: {message}', flush=True)
                else:
                    if isinstance(error, InvalidArchive):
                        print(f'Skipped {archive.name}: {message}', flush=True)
                        handled[archive] = state
                    else:
                        print(f'Waiting to retry {archive.name}: {message}', flush=True)
                        errors[archive] = (state, message)
            else:
                if workspace is not None:
                    status = 'Imported' if workspace.archive_imported else 'Already imported'
                    print(f'{status} {archive.name} as batch {workspace.batch_id}.', flush=True)
                    handled[archive] = state
        observed = current
        handled = {path: handled[path] for path in current if path in handled}
        errors = {path: errors[path] for path in archives if path in errors and path not in handled}
        sleep(1)
