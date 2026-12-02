import { useEffect, useId, useRef, type ReactNode } from "react";
import { X } from "lucide-react";

export function Panel({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`panel ${className}`}>{children}</section>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="empty"><strong>{title}</strong>{children && <p>{children}</p>}</div>;
}

export function Modal({ title, closeLabel, onClose, children }: {
  title: string; closeLabel: string; onClose: () => void; children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = ref.current;
    const trigger = document.activeElement;
    if (dialog && typeof dialog.showModal === "function") {
      dialog.showModal();
      return () => {
        dialog.close();
        if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
      };
    }
    dialog?.setAttribute("open", "");
  }, []);
  return <dialog ref={ref} aria-labelledby={id} onCancel={event => { event.preventDefault(); onClose(); }}>
    <header className="modal-header"><h2 id={id}>{title}</h2>
      <button type="button" className="icon-button" aria-label={closeLabel} title={closeLabel} onClick={onClose}><X size={19}/></button>
    </header>
    {children}
  </dialog>;
}

export function IconButton({ label, onClick, children, pressed }: {
  label: string; onClick: () => void; children: ReactNode; pressed?: boolean;
}) {
  return <button type="button" className="icon-button tooltip" aria-label={label} aria-pressed={pressed} onClick={onClick}>
    {children}<span aria-hidden="true">{label}</span>
  </button>;
}
