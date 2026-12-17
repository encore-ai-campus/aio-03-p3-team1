import { useEffect, useRef } from 'react'
import Icon from './Icon.jsx'

export default function Modal({ id, titleId, label, onDismiss, children }) {
  const ref = useRef(null)

  useEffect(() => {
    const dialog = ref.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  function dismissBackdrop(event) {
    if (event.target !== event.currentTarget) return
    const bounds = event.currentTarget.getBoundingClientRect()
    if (
      event.clientX < bounds.left ||
      event.clientX > bounds.right ||
      event.clientY < bounds.top ||
      event.clientY > bounds.bottom
    )
      onDismiss()
  }

  return (
    <dialog
      id={id}
      ref={ref}
      aria-labelledby={titleId}
      aria-label={label}
      onClick={dismissBackdrop}
      onCancel={(event) => {
        event.preventDefault()
        onDismiss()
      }}
    >
      {children}
    </dialog>
  )
}

export function ModalHeading({ id, children, closeLabel, onDismiss }) {
  return (
    <div className="dialog-header">
      <h2 id={id}>{children}</h2>
      <button
        className="icon-btn"
        type="button"
        aria-label={closeLabel}
        onClick={onDismiss}
      >
        <Icon name="close" />
      </button>
    </div>
  )
}
