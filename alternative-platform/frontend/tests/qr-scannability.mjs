import assert from 'node:assert/strict';
import QRCode from 'qrcode';
import jsQR from 'jsqr';

/**
 * Verifies that tokens generated with `qrcode` (matching QrMatrixDisplay.tsx)
 * produce a genuine ISO/IEC 18004 QR code that decodes identically via `jsqr`.
 */
const testTokens = [
  'PQR_test_personal_one_time_token_123456',
  'SQR_test_shared_rotating_challenge_987654',
];

for (const token of testTokens) {
  const qr = QRCode.create(token, { errorCorrectionLevel: 'M' });
  const moduleCount = qr.modules.size;
  const quietZone = 4;
  const scale = 6;
  const dim = (moduleCount + quietZone * 2) * scale;
  const rgba = new Uint8ClampedArray(dim * dim * 4);

  // Fill white background
  rgba.fill(255);

  for (let r = 0; r < moduleCount; r++) {
    for (let c = 0; c < moduleCount; c++) {
      if (qr.modules.data[r * moduleCount + c]) {
        const y0 = (r + quietZone) * scale;
        const x0 = (c + quietZone) * scale;
        for (let dy = 0; dy < scale; dy++) {
          for (let dx = 0; dx < scale; dx++) {
            const idx = ((y0 + dy) * dim + (x0 + dx)) * 4;
            rgba[idx] = 15;
            rgba[idx + 1] = 42;
            rgba[idx + 2] = 74;
            rgba[idx + 3] = 255;
          }
        }
      }
    }
  }

  const decoded = jsQR(rgba, dim, dim);
  assert.ok(decoded, `Failed to decode QR for token: ${token}`);
  assert.equal(decoded.data, token, 'Decoded QR payload must exactly match input token');
  console.log(`PASS: QR generated & decoded round-trip for "${token}" (${moduleCount}x${moduleCount} modules)`);
}
