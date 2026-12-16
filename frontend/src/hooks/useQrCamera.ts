import { useCallback, useEffect, useRef, useState } from 'react'

import { getQrDetector } from '@/lib/qrDetector'

export type CameraState = 'starting' | 'running' | 'denied' | 'unavailable' | 'insecure'

const SCAN_EVERY_MS = 150

type TorchCapabilities = MediaTrackCapabilities & { torch?: boolean }

function support(): CameraState | null {
  if (typeof window === 'undefined') return 'unavailable'
  if (!window.isSecureContext) return 'insecure'
  if (!navigator.mediaDevices?.getUserMedia) return 'unavailable'
  return null
}

/**
 * The rear camera, read for QR codes about 7 times a second while `enabled`. Calls `onRead`
 * with each code's text (often the same one many times: the caller decides what to ignore).
 * The torch can be toggled where the camera supports it (most Android phones).
 */
export function useQrCamera({
  enabled,
  onRead,
}: {
  enabled: boolean
  onRead: (text: string) => void
}) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const trackRef = useRef<MediaStreamTrack | null>(null)
  const onReadRef = useRef(onRead)
  const [result, setResult] = useState<CameraState>('starting')
  const [torch, setTorch] = useState({ supported: false, on: false })
  const unsupported = support()

  useEffect(() => {
    onReadRef.current = onRead
  })

  useEffect(() => {
    if (!enabled || unsupported) return
    let stopped = false
    let stream: MediaStream | null = null
    let timer: number | undefined

    async function start() {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: false,
          video: {
            facingMode: { ideal: 'environment' },
            width: { ideal: 1280 },
            height: { ideal: 720 },
          },
        })
      } catch (err) {
        if (!stopped) {
          setResult(
            err instanceof DOMException && err.name === 'NotAllowedError'
              ? 'denied'
              : 'unavailable',
          )
        }
        return
      }
      const video = videoRef.current
      if (stopped || !video) {
        stream.getTracks().forEach((t) => t.stop())
        return
      }
      video.srcObject = stream
      await video.play().catch(() => undefined)
      const track = stream.getVideoTracks()[0] ?? null
      trackRef.current = track
      const caps = track?.getCapabilities?.() as TorchCapabilities | undefined
      setTorch({ supported: Boolean(caps?.torch), on: false })
      setResult('running')

      const detector = await getQrDetector().catch(() => null)
      if (!detector) {
        if (!stopped) setResult('unavailable')
        return
      }
      const tick = async () => {
        if (stopped) return
        if (video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA) {
          try {
            const [first] = await detector.detect(video)
            if (first?.rawValue && !stopped) onReadRef.current(first.rawValue)
          } catch {
            // A frame that can't be read (e.g. while the camera refocuses): try the next one.
          }
        }
        timer = window.setTimeout(() => void tick(), SCAN_EVERY_MS)
      }
      void tick()
    }

    void start()
    return () => {
      stopped = true
      window.clearTimeout(timer)
      stream?.getTracks().forEach((t) => t.stop())
      trackRef.current = null
    }
  }, [enabled, unsupported])

  const toggleTorch = useCallback(async () => {
    const track = trackRef.current
    if (!track) return
    const on = !torch.on
    try {
      await track.applyConstraints({ advanced: [{ torch: on } as MediaTrackConstraintSet] })
      setTorch((t) => ({ ...t, on }))
    } catch {
      setTorch({ supported: false, on: false })
    }
  }, [torch.on])

  return {
    videoRef,
    state: unsupported ?? result,
    torchSupported: torch.supported,
    torchOn: torch.on,
    toggleTorch,
  }
}
