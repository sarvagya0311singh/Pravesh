/**
 * Reading QR codes from the camera (D-056). Browsers with a native BarcodeDetector that
 * supports QR (Chrome on Android) use it. Everywhere else (iPhone Safari, Firefox) the
 * `barcode-detector` ponyfill (ZXing compiled to WebAssembly) is loaded on demand, with its
 * .wasm file served by us rather than a CDN, so it is cached with the app.
 */

export interface QrDetector {
  detect(source: HTMLVideoElement): Promise<{ rawValue: string }[]>
}

interface NativeDetectorClass {
  new (options: { formats: string[] }): QrDetector
  getSupportedFormats?: () => Promise<string[]>
}

let detector: Promise<QrDetector> | null = null

async function create(): Promise<QrDetector> {
  const Native = (globalThis as { BarcodeDetector?: NativeDetectorClass }).BarcodeDetector
  if (Native) {
    const formats: string[] = (await Native.getSupportedFormats?.().catch(() => [])) ?? []
    if (formats.includes('qr_code')) return new Native({ formats: ['qr_code'] })
  }
  const [{ BarcodeDetector, prepareZXingModule }, { default: wasmUrl }] = await Promise.all([
    import('barcode-detector/ponyfill'),
    import('zxing-wasm/reader/zxing_reader.wasm?url'),
  ])
  prepareZXingModule({
    overrides: {
      locateFile: (path: string, prefix: string) =>
        path.endsWith('.wasm') ? wasmUrl : prefix + path,
    },
  })
  return new BarcodeDetector({ formats: ['qr_code'] })
}

/** One shared detector per page load. */
export function getQrDetector(): Promise<QrDetector> {
  detector ??= create().catch((err: unknown) => {
    detector = null
    throw err
  })
  return detector
}
