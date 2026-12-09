import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Info, X } from 'lucide-react';
import { getGlossaryEntry, type GlossaryEntry } from '../data/glossary';

const POPOVER_EVENT = 'bankquant-help-popover-open';

function resolveEntry(termKey: string, overrideEntry?: Partial<GlossaryEntry>): GlossaryEntry | null {
  const base = getGlossaryEntry(termKey);
  if (!base && !overrideEntry?.meaning) return null;
  return {
    key: termKey,
    term: overrideEntry?.term || base?.term || termKey,
    category: overrideEntry?.category || base?.category || 'Financial Terminology',
    shortText: overrideEntry?.shortText || base?.shortText || '',
    meaning: overrideEntry?.meaning || base?.meaning || '',
    interpretation: overrideEntry?.interpretation || base?.interpretation || '',
    formula: overrideEntry?.formula || base?.formula,
  };
}

export function InfoIcon({
  termKey,
  overrideEntry,
  size = 13,
}: {
  termKey: string;
  overrideEntry?: Partial<GlossaryEntry>;
  size?: number;
}) {
  const entry = resolveEntry(termKey, overrideEntry);
  const uid = useId();
  const popoverId = `help-pop-${uid.replace(/:/g, '')}`;
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const closeTimerRef = useRef<number | null>(null);

  const [hoverOpen, setHoverOpen] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number; width: number; ready: boolean }>({
    top: -9999,
    left: -9999,
    width: 300,
    ready: false,
  });

  const isOpen = pinned || hoverOpen;

  const clearCloseTimer = () => {
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
  };

  const scheduleHoverClose = () => {
    clearCloseTimer();
    closeTimerRef.current = window.setTimeout(() => {
      setHoverOpen(false);
    }, 130);
  };

  useEffect(() => {
    return () => clearCloseTimer();
  }, []);

  // Broadcast open so at most one contextual popover clutters the screen at once
  useEffect(() => {
    if (!isOpen) return;
    window.dispatchEvent(new CustomEvent(POPOVER_EVENT, { detail: popoverId }));
  }, [isOpen, popoverId]);

  useEffect(() => {
    const onOtherOpen = (ev: Event) => {
      const custom = ev as CustomEvent<string>;
      if (custom.detail !== popoverId) {
        setPinned(false);
        setHoverOpen(false);
      }
    };
    window.addEventListener(POPOVER_EVENT, onOtherOpen);
    return () => window.removeEventListener(POPOVER_EVENT, onOtherOpen);
  }, [popoverId]);

  // Escape & outside pointer dismissal
  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        setPinned(false);
        setHoverOpen(false);
      }
    };

    const handlePointerDown = (e: PointerEvent) => {
      const target = e.target as Node | null;
      if (!target) return;
      if (triggerRef.current?.contains(target)) return;
      if (popoverRef.current?.contains(target)) return;
      setPinned(false);
      setHoverOpen(false);
    };

    document.addEventListener('keydown', handleKeyDown);
    document.addEventListener('pointerdown', handlePointerDown);
    return () => {
      document.removeEventListener('keydown', handleKeyDown);
      document.removeEventListener('pointerdown', handlePointerDown);
    };
  }, [isOpen]);

  // Viewport-clamped positioning (never clipped by tables or off-screen on 390px mobile)
  useLayoutEffect(() => {
    if (!isOpen) {
      setCoords((prev) => (prev.ready ? { ...prev, ready: false } : prev));
      return;
    }

    const updatePosition = () => {
      const btn = triggerRef.current;
      const pop = popoverRef.current;
      if (!btn || !pop) return;

      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const margin = 8;
      const desiredWidth = Math.min(312, vw - margin * 2);

      const triggerRect = btn.getBoundingClientRect();
      const popRect = pop.getBoundingClientRect();
      const popHeight = Math.max(popRect.height || 120, 80);

      let left = triggerRect.left + triggerRect.width / 2 - desiredWidth / 2;
      left = Math.max(margin, Math.min(left, vw - desiredWidth - margin));

      let top = triggerRect.bottom + 8;
      if (top + popHeight > vh - margin) {
        const aboveTop = triggerRect.top - popHeight - 8;
        top = aboveTop >= margin ? aboveTop : Math.max(margin, vh - popHeight - margin);
      }

      setCoords({ top, left, width: desiredWidth, ready: true });
    };

    updatePosition();
    window.addEventListener('scroll', updatePosition, true);
    window.addEventListener('resize', updatePosition);
    return () => {
      window.removeEventListener('scroll', updatePosition, true);
      window.removeEventListener('resize', updatePosition);
    };
  }, [isOpen]);

  if (!entry) return null;

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        className={`help-icon-btn ${isOpen ? 'active' : ''}`}
        data-help-key={entry.key}
        data-help-term={entry.term}
        aria-label={`Explain ${entry.term}`}
        aria-expanded={isOpen}
        aria-controls={isOpen ? popoverId : undefined}
        onPointerEnter={(e) => {
          if (e.pointerType !== 'touch') {
            clearCloseTimer();
            setHoverOpen(true);
          }
        }}
        onPointerLeave={(e) => {
          if (e.pointerType !== 'touch' && !pinned) {
            scheduleHoverClose();
          }
        }}
        onFocus={(e) => {
          // Only trigger hover-style focus preview on keyboard focus-visible if needed, click toggles cleanly
          if (e.currentTarget.matches(':focus-visible') && !pinned) {
            setHoverOpen(true);
          }
        }}
        onBlur={() => {
          if (!pinned) {
            scheduleHoverClose();
          }
        }}
        onMouseDown={(e) => {
          e.stopPropagation();
        }}
        onClick={(e) => {
          e.stopPropagation();
          e.preventDefault();
          clearCloseTimer();
          setPinned((prev) => {
            const next = !prev;
            if (!next) setHoverOpen(false);
            return next;
          });
        }}
      >
        <Info size={size} aria-hidden="true" />
      </button>

      {isOpen &&
        createPortal(
          <div
            ref={popoverRef}
            id={popoverId}
            role="dialog"
            aria-label={entry.term}
            className="help-popover"
            data-help-popover-key={entry.key}
            style={{
              top: `${coords.top}px`,
              left: `${coords.left}px`,
              width: `${coords.width}px`,
              opacity: coords.ready ? 1 : 0,
            }}
            onPointerEnter={() => clearCloseTimer()}
            onPointerLeave={(e) => {
              if (e.pointerType !== 'touch' && !pinned) {
                scheduleHoverClose();
              }
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="help-popover-header">
              <span className="help-popover-category">{entry.category}</span>
              <button
                type="button"
                className="help-popover-close"
                aria-label={`Close ${entry.term} explanation`}
                onClick={(e) => {
                  e.stopPropagation();
                  setPinned(false);
                  setHoverOpen(false);
                }}
              >
                <X size={13} aria-hidden="true" />
              </button>
            </div>
            <div className="help-popover-title">{entry.term}</div>
            <p className="help-popover-meaning">{entry.meaning}</p>
            {entry.interpretation && (
              <p className="help-popover-interp">{entry.interpretation}</p>
            )}
            {entry.formula && (
              <div className="help-popover-formula">
                <span className="help-popover-formula-label">Formula / Rule:</span>{' '}
                <span className="mono">{entry.formula}</span>
              </div>
            )}
          </div>,
          document.body
        )}
    </>
  );
}

export function TermLabel({
  label,
  termKey,
  className = '',
}: {
  label: React.ReactNode;
  termKey: string;
  className?: string;
}) {
  return (
    <span className={`term-label-wrap ${className}`.trim()}>
      <span>{label}</span>
      <InfoIcon termKey={termKey} />
    </span>
  );
}

export function PermanentExplanation({
  termKey,
  text,
  className = '',
}: {
  termKey?: string;
  text?: string;
  className?: string;
}) {
  const entry = termKey ? getGlossaryEntry(termKey) : undefined;
  const resolved = text ?? entry?.shortText;
  if (!resolved) return null;
  return (
    <p
      className={`help-permanent-note ${className}`.trim()}
      data-help-note={termKey || 'custom'}
    >
      {resolved}
    </p>
  );
}
