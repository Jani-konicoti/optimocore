"""Presentation settings for the reference DataValidation workspace."""

from pathlib import Path


CHROME = '#f0f0f0'
PAPER = '#ffffff'
SCAN_BED = '#808080'
PENDING = '#ffff00'
ICON_DIRECTORY = Path(__file__).resolve().parents[1] / '.local' / 'runtime' / 'classic-review-icons'

LABELS = {
    'Open batch': 'Apri batch',
    'Resume batch': 'Riprendi batch',
    'Review batch': 'Consulta batch',
    'Choose job…': 'Scegli applicazione…',
    'Reopen batch': 'Riapri batch',
    'Pause batch': 'Interrompi batch',
    'Complete batch': 'Completa batch',
    'Export PDFs': 'Esporta PDF',
    'Import TIFF Folder': 'Importa cartella TIFF',
    'Import TIFF Files': 'Importa file TIFF',
    'Import TIFFs by Barcode': 'Importa TIFF per barcode',
    'Import TIFFs for Barcode Review': 'Importa TIFF per verifica barcode',
    'Recognize Barcodes and Import TIFFs': 'Riconosci barcode e importa TIFF',
    'Review preferences…': 'Opzioni…',
    'Unresolved documents…': 'Documenti da correggere…',
    'Previous unresolved document': 'Documento da correggere precedente',
    'Next unresolved document': 'Documento da correggere successivo',
    'Windows OCR for imports': 'OCR Windows per importazione',
    'Organize pages…': 'Paginazione…',
    'Sticky note…': 'Nota…',
    'Rectangular highlight': 'Evidenziatore rettangolare',
    'Erase highlight': 'Cancella evidenziazione',
    'Rerun OCR': 'Ripeti OCR',
    'Batch correction history': 'Storico correzioni batch',
    'Scan': 'Inserimento',
    'Thumbnails': 'Miniature',
    'Fit page': 'Adatta pagina',
    'Fit width': 'Adatta larghezza',
    'Fit height': 'Adatta altezza',
    'Zoom in': 'Ingrandisci',
    'Zoom out': 'Riduci',
    'Reading ruler': 'Righello',
    'First document': 'Primo documento',
    'Previous document': 'Documento precedente',
    'Next document': 'Documento successivo',
    'Last document': 'Ultimo documento',
    'First needing correction': 'Primo da correggere',
    'Last edited': 'Ultimo modificato',
    'Previous scan file': 'Immagine precedente',
    'Next scan file': 'Immagine successiva',
    'Previous TIFF page': 'Pagina TIFF precedente',
    'Next TIFF page': 'Pagina TIFF successiva',
    'First TIFF frame': 'Prima pagina TIFF',
    'Last TIFF frame': 'Ultima pagina TIFF',
    'Rotate left': 'Ruota a sinistra',
    'Rotate 180°': 'Ruota di 180°',
    'Rotate right': 'Ruota a destra',
    'Rotation options': 'Opzioni rotazione',
    'Split before this page': 'Nuovo documento',
    'Merge with previous document': 'Accorpa al precedente',
    'Delete document': 'Cancella documento',
    'Restore document': 'Ripristina documento',
}

CORRESPONDENCE_FIELDS = {
    'BOX_NUMBER': 'Scatola',
    'RECEIPT_DATE': 'Data Ricezione',
    'DOCUMENT_TYPE': 'Tipo Documento',
    'FULL_BARCODE': 'Barcode Completo',
    'LOOKUP_BARCODE': 'Barcode Ricerca',
    'CUSTOMER_CODE': 'Codice Cliente',
    'CUSTOMER_NAME': 'Cognome / Ragione Sociale',
    'CONTACT_NAME': 'Nome / Denominazione Sociale',
    'TAX_ID': 'Codice Fiscale / Partita IVA',
    'STREET_ADDRESS': 'Indirizzo',
    'CITY': 'Città',
    'PROVINCE': 'Provincia',
    'POSTAL_CODE': 'Cap',
    'INTERNAL_CUSTOMER_ID': 'FW_IDCliente',
    'REFERENCE': 'Conferma Dati',
}
