import { useRef, useState } from 'react'
import { uploadFile } from '../api'

const ACCEPTED = ['.csv', '.xlsx', '.xls']
const MAX_SIZE_BYTES = 5 * 1024 * 1024

function hasValidExtension(name) {
  const lower = name.toLowerCase()
  return ACCEPTED.some((ext) => lower.endsWith(ext))
}

export default function UploadZone({ onUploaded }) {
  const inputRef = useRef(null)
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [result, setResult] = useState(null) // { type: 'ok' | 'error', text }

  async function handleFile(file) {
    if (uploading || !file) return
    if (!hasValidExtension(file.name)) {
      setResult({ type: 'error', text: 'Formato no soportado. Sube un archivo .csv, .xlsx o .xls.' })
      return
    }
    if (file.size > MAX_SIZE_BYTES) {
      setResult({ type: 'error', text: 'El archivo es demasiado grande. El tamaño máximo es 5 MB.' })
      if (inputRef.current) inputRef.current.value = ''
      return
    }
    setUploading(true)
    setResult(null)
    try {
      const { imported, duplicates, skipped, warning } = await uploadFile(file)
      const dupText = duplicates > 0 ? ` (${duplicates} duplicados omitidos)` : ''
      const skippedText = skipped > 0 ? ` · ${skipped} filas no se pudieron leer` : ''
      const text = `Se importaron ${imported} movimientos${dupText}${skippedText}`
      setResult({ type: 'ok', text, warning: warning || null })
      await onUploaded()
    } catch (err) {
      setResult({ type: 'error', text: err.message })
    } finally {
      setUploading(false)
      if (inputRef.current) inputRef.current.value = ''
    }
  }

  function handleDrop(event) {
    event.preventDefault()
    setDragging(false)
    handleFile(event.dataTransfer.files[0])
  }

  return (
    <section className="card upload" aria-label="Subir cartola">
      <div
        className={`dropzone${dragging && !uploading ? ' dropzone--active' : ''}${uploading ? ' dropzone--disabled' : ''}`}
        aria-disabled={uploading}
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
      >
        <p className="dropzone__text">
          {uploading ? 'Subiendo y categorizando…' : 'Arrastra tu cartola aquí (.csv, .xlsx, .xls)'}
        </p>
        <label className="button button--primary" htmlFor="file-input">
          Elegir archivo
        </label>
        <input
          ref={inputRef}
          id="file-input"
          className="visually-hidden"
          type="file"
          accept={ACCEPTED.join(',')}
          disabled={uploading}
          onChange={(e) => handleFile(e.target.files[0])}
        />
      </div>
      {result && (
        <p
          className={`message message--${result.type}`}
          role={result.type === 'error' ? 'alert' : 'status'}
        >
          {result.text}
        </p>
      )}
      {result?.warning && (
        <p className="message message--warning" role="status">
          {result.warning}
        </p>
      )}
    </section>
  )
}
