import { useState } from 'react'

import { downloadProtectedDocument, getApiErrorMessage } from '../../services/api.js'

export function DocumentDownloadButton({
  documentId,
  filename,
  label = 'Download PDF',
  className = 'btn btn-outline-primary btn-sm',
  onError,
}) {
  const [downloading, setDownloading] = useState(false)
  const [localError, setLocalError] = useState('')

  const handleClick = async () => {
    setDownloading(true)
    setLocalError('')
    try {
      await downloadProtectedDocument(documentId, filename || `document-${documentId}.pdf`)
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Unable to download this document.')
      if (onError) {
        onError(msg)
      } else {
        setLocalError(msg)
      }
    } finally {
      setDownloading(false)
    }
  }

  return (
    <span className="d-inline-flex flex-column align-items-start gap-1">
      <button
        type="button"
        className={className}
        onClick={handleClick}
        disabled={!documentId || downloading}
      >
        {downloading ? 'Downloading…' : label}
      </button>
      {localError && <span className="small text-danger">{localError}</span>}
    </span>
  )
}
