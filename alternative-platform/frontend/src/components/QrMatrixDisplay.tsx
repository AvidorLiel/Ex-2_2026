import React, { useMemo } from 'react';
import QRCode from 'qrcode';

interface QrMatrixDisplayProps {
  value: string;
  size?: number;
  label?: string;
}

/**
 * Genuine ISO/IEC 18004 standards-compliant QR code SVG renderer using `qrcode`.
 * Scannable by mobile cameras, browser BarcodeDetector, and jsQR.
 */
export const QrMatrixDisplay: React.FC<QrMatrixDisplayProps> = ({
  value,
  size = 180,
  label,
}) => {
  const { modules, moduleCount } = useMemo(() => {
    const qr = QRCode.create(value || ' ', { errorCorrectionLevel: 'M' });
    return {
      modules: qr.modules.data,
      moduleCount: qr.modules.size,
    };
  }, [value]);

  const quietZone = 2;
  const totalModules = moduleCount + quietZone * 2;
  const cell = size / totalModules;

  const rects = useMemo(() => {
    const items: { x: number; y: number }[] = [];
    for (let r = 0; r < moduleCount; r++) {
      for (let c = 0; c < moduleCount; c++) {
        if (modules[r * moduleCount + c]) {
          items.push({ x: (c + quietZone) * cell, y: (r + quietZone) * cell });
        }
      }
    }
    return items;
  }, [modules, moduleCount, cell]);

  return (
    <div className="inline-flex flex-col items-center gap-2 bg-white p-3 rounded-xl border border-slate-200 shadow-sm">
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        role="img"
        aria-label={label || 'QR Code'}
        className="rounded"
      >
        <rect width={size} height={size} fill="#ffffff" />
        {rects.map((pt, idx) => (
          <rect
            key={idx}
            x={pt.x}
            y={pt.y}
            width={cell + 0.15}
            height={cell + 0.15}
            fill="#0F2A4A"
          />
        ))}
      </svg>
      {label && (
        <span className="text-[11px] font-mono text-slate-500 max-w-[200px] truncate" dir="ltr">
          <bdi>{label}</bdi>
        </span>
      )}
    </div>
  );
};
