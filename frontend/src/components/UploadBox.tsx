import { useId, useRef, useState } from 'react';
import { FileText, Image as ImageIcon, UploadCloud, X } from 'lucide-react';
import { cn } from '../lib/utils';

export interface UploadPreview {
  id: string;
  name: string;
  url?: string;
}

export function UploadBox({
  title,
  hint,
  accept = 'image/jpeg,image/png,image/webp',
  multiple = false,
  maxFiles = 4,
  maxSizeMb = 10,
  onFiles,
  previews = [],
  onRemove,
  icon,
  compact = false,
  className,
}: {
  title: string;
  hint?: string;
  accept?: string;
  multiple?: boolean;
  maxFiles?: number;
  maxSizeMb?: number;
  onFiles: (files: File[]) => void;
  previews?: UploadPreview[];
  onRemove?: (id: string) => void;
  icon?: React.ReactNode;
  compact?: boolean;
  className?: string;
}) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFiles = (list: FileList | null) => {
    if (!list || list.length === 0) return;
    const files = Array.from(list);
    const accepted = accept.split(',').map((s) => s.trim());
    const badType = files.find((f) => !accepted.some((a) => (a.endsWith('/*') ? f.type.startsWith(a.slice(0, -1)) : f.type === a)));
    if (badType) {
      setError('That file type isn’t supported here. Try a JPG, PNG or WebP image.');
      return;
    }
    const tooBig = files.find((f) => f.size > maxSizeMb * 1024 * 1024);
    if (tooBig) {
      setError(`That file is larger than ${maxSizeMb} MB. Try a smaller one.`);
      return;
    }
    if (files.length > maxFiles) {
      setError(`You can add up to ${maxFiles} file${maxFiles > 1 ? 's' : ''}.`);
      onFiles(files.slice(0, maxFiles));
      return;
    }
    setError(null);
    onFiles(files);
  };

  return (
    <div className={cn('upload-box', compact && 'upload-box--compact', drag && 'is-drag', className)}>
      <label
        htmlFor={inputId}
        className="upload-box__drop"
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          handleFiles(e.dataTransfer.files);
        }}
      >
        <span className="upload-box__icon">{icon ?? <UploadCloud size={21} />}</span>
        <span className="upload-box__copy">
          <span className="upload-box__title">{title}</span>
          <span className="upload-box__hint">{hint ?? `JPG, PNG or WebP · up to ${maxSizeMb} MB`}</span>
        </span>
        <span className="upload-box__action">Choose file{multiple ? 's' : ''}</span>
        <input
          ref={inputRef}
          id={inputId}
          type="file"
          accept={accept}
          multiple={multiple}
          className="visually-hidden"
          onChange={(e) => {
            handleFiles(e.target.files);
            if (inputRef.current) inputRef.current.value = '';
          }}
        />
      </label>
      {error && <p className="field__error upload-box__error">{error}</p>}
      {previews.length > 0 && (
        <ul className="upload-previews">
          {previews.map((p) => (
            <li key={p.id} className="upload-preview">
              <div className="upload-preview__thumb">
                {p.url ? <img src={p.url} alt="" /> : <FileText size={20} />}
              </div>
              <div className="upload-preview__copy">
                <span className="upload-preview__name">{p.name}</span>
                <span className="upload-preview__meta">
                  <ImageIcon size={12} /> Added
                </span>
              </div>
              {onRemove && (
                <button type="button" className="upload-preview__remove" aria-label={`Remove ${p.name}`} onClick={() => onRemove(p.id)}>
                  <X size={15} />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
