import { useCallback, useEffect, useRef, useState } from 'react';
import { FilesetResolver, FaceLandmarker } from '@mediapipe/tasks-vision';
import {
  Camera,
  Cpu,
  Eye,
  EyeOff,
  FileVideo,
  Lock,
  Pause,
  Play,
  RefreshCw,
  ScanFace,
  Unlock,
  Upload
} from 'lucide-react';
import { computeFaceRoiBounds, extractRoisFromLandmarks } from '../../../roiExtractor.js';
import {
  analyzeFrameSignal,
  isInfraredCameraLabel,
  isVirtualCameraLabel,
  pickPreferredPhysicalCamera
} from '../../../cameraSelect.js';

const ROI_COLORS = {
  forehead: '#34d399',
  leftCheek: '#38bdf8',
  rightCheek: '#a78bfa'
};

async function createFaceLandmarker(preferCpu = false) {
  const vision = await FilesetResolver.forVisionTasks('./wasm-1.4.0');
  const baseOptions = {
    runningMode: 'VIDEO',
    numFaces: 1,
    minFaceDetectionConfidence: 0.5,
    minFacePresenceConfidence: 0.5,
    minTrackingConfidence: 0.5,
    outputFaceBlendshapes: false,
    outputFacialTransformationMatrixes: false
  };

  if (!preferCpu) {
    try {
      return {
        landmarker: await FaceLandmarker.createFromOptions(vision, {
          ...baseOptions,
          baseOptions: { modelAssetPath: './models/face_landmarker.task', delegate: 'GPU' }
        }),
        delegate: 'GPU'
      };
    } catch {
      // Fall through to CPU delegate below
    }
  }

  return {
    landmarker: await FaceLandmarker.createFromOptions(vision, {
      ...baseOptions,
      baseOptions: { modelAssetPath: './models/face_landmarker.task', delegate: 'CPU' }
    }),
    delegate: 'CPU'
  };
}

function makeWorkCanvas(w, h) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  return c;
}

const SMOOTH_CHECK_INDICES = [10, 151, 117, 346, 33, 263, 1];

/**
 * Speed-adaptive exponential smoother over MediaPipe normalized landmarks.
 * Eliminates +/-1.5px frame-to-frame polygon edge jitter while sitting still
 * without lagging behind intentional head motion.
 */
function smoothLandmarks(raw, prev) {
  if (!prev || prev.length !== raw.length) {
    return raw.map((lm) => ({ x: lm.x, y: lm.y, z: lm.z || 0 }));
  }
  let dispSum = 0;
  let dispCount = 0;
  for (const idx of SMOOTH_CHECK_INDICES) {
    const r = raw[idx];
    const p = prev[idx];
    if (r && p) {
      dispSum += Math.hypot(r.x - p.x, r.y - p.y);
      dispCount += 1;
    }
  }
  const meanDisp = dispCount > 0 ? dispSum / dispCount : 0;
  const alpha = meanDisp < 0.004 ? 0.22 : meanDisp < 0.015 ? 0.5 : 0.85;
  const inv = 1 - alpha;
  for (let i = 0; i < raw.length; i += 1) {
    const r = raw[i];
    const p = prev[i];
    p.x = inv * p.x + alpha * r.x;
    p.y = inv * p.y + alpha * r.y;
    p.z = inv * p.z + alpha * (r.z || 0);
  }
  return prev;
}

export default function CameraFeed({
  sourceMode,
  onSourceModeChange,
  onFrameSample,
  onNeuralCrop,
  onLoadNeuralModel,
  neuralStatus,
  onResetSession,
  trackingState,
  roiQualities,
  bufferProgress,
  statusMessage
}) {
  const videoRef = useRef(null);
  const overlayCanvasRef = useRef(null);
  const detectCanvasRef = useRef(null);
  const roiCanvasRef = useRef(null);
  const cropCanvasRef = useRef(null);
  const landmarkerRef = useRef(null);
  const streamRef = useRef(null);
  const trackReaderRef = useRef(null);
  const videoUrlRef = useRef(null);
  const prevCentroidRef = useRef(null);
  const smoothedLandmarksRef = useRef(null);
  const lastDetectTsRef = useRef(-1);
  const lastSampleTsRef = useRef(-1);
  const loopTokenRef = useRef(0);

  const [isStreaming, setIsStreaming] = useState(false);
  const [facingMode, setFacingMode] = useState('user');
  const [devices, setDevices] = useState([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState('');
  const [isBlurred, setIsBlurred] = useState(false);
  const [showRois, setShowRois] = useState(true);
  const [modelState, setModelState] = useState('loading');
  const [delegateLabel, setDelegateLabel] = useState('');
  const [capturePathLabel, setCapturePathLabel] = useState('');
  const [errorMsg, setErrorMsg] = useState(null);
  const [aeLocked, setAeLocked] = useState(false);
  const [aeSupported, setAeSupported] = useState(false);
  const [videoFileName, setVideoFileName] = useState(null);
  const [aspectRatio, setAspectRatio] = useState('16 / 9');
  const [placeholderNotice, setPlaceholderNotice] = useState(null);

  const showRoisRef = useRef(showRois);
  const sourceModeRef = useRef(sourceMode);
  const facingModeRef = useRef(facingMode);
  const selectedDeviceIdRef = useRef(selectedDeviceId);
  const devicesRef = useRef(devices);
  const activeTrackLabelRef = useRef('');
  const prevDiagSampleRef = useRef(null);
  const lastDiagCheckTsRef = useRef(-1);
  const staticFrameStreakRef = useRef(0);
  const cpuFallbackAttemptedRef = useRef(false);
  const neuralLoadedRef = useRef(Boolean(neuralStatus?.loaded));
  const neuralDimsRef = useRef({ w: neuralStatus?.width || 72, h: neuralStatus?.height || 72 });

  useEffect(() => {
    showRoisRef.current = showRois;
  }, [showRois]);

  useEffect(() => {
    sourceModeRef.current = sourceMode;
  }, [sourceMode]);

  useEffect(() => {
    facingModeRef.current = facingMode;
  }, [facingMode]);

  useEffect(() => {
    selectedDeviceIdRef.current = selectedDeviceId;
  }, [selectedDeviceId]);

  useEffect(() => {
    devicesRef.current = devices;
  }, [devices]);

  useEffect(() => {
    neuralLoadedRef.current = Boolean(neuralStatus?.loaded);
    neuralDimsRef.current = {
      w: neuralStatus?.width || 72,
      h: neuralStatus?.height || 72
    };
  }, [neuralStatus]);

  const refreshDevices = useCallback(async () => {
    if (!navigator.mediaDevices?.enumerateDevices) return [];
    try {
      const list = await navigator.mediaDevices.enumerateDevices();
      const videoInputs = list.filter((d) => d.kind === 'videoinput');
      devicesRef.current = videoInputs;
      setDevices(videoInputs);
      if (videoInputs.length > 0 && !selectedDeviceIdRef.current) {
        const preferred = pickPreferredPhysicalCamera(videoInputs, facingModeRef.current);
        if (preferred) {
          selectedDeviceIdRef.current = preferred.deviceId;
          setSelectedDeviceId(preferred.deviceId);
        }
      }
      return videoInputs;
    } catch {
      return [];
    }
  }, []);

  const stopStream = useCallback(() => {
    loopTokenRef.current += 1;
    prevCentroidRef.current = null;
    smoothedLandmarksRef.current = null;
    lastSampleTsRef.current = -1;
    prevDiagSampleRef.current = null;
    lastDiagCheckTsRef.current = -1;
    staticFrameStreakRef.current = 0;
    activeTrackLabelRef.current = '';
    setPlaceholderNotice(null);

    if (trackReaderRef.current) {
      const reader = trackReaderRef.current;
      trackReaderRef.current = null;
      reader.cancel().catch(() => null);
    }

    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) {
        track.stop();
      }
      streamRef.current = null;
    }

    const video = videoRef.current;
    if (video) {
      video.pause();
      video.srcObject = null;
      if (sourceModeRef.current === 'camera') {
        video.removeAttribute('src');
      }
    }
    setIsStreaming(false);
    setAeLocked(false);
    setAeSupported(false);
    setCapturePathLabel('');
  }, []);

  useEffect(() => {
    let cancelled = false;
    createFaceLandmarker()
      .then((res) => {
        if (cancelled) {
          res.landmarker.close();
          return;
        }
        landmarkerRef.current = res;
        setDelegateLabel(res.delegate);
        setModelState('ready');
      })
      .catch((err) => {
        if (!cancelled) {
          setModelState('error');
          setErrorMsg(
            err instanceof Error
              ? `Face model failed to load: ${err.message}`
              : 'Face landmarker model failed to load.'
          );
        }
      });

    refreshDevices();
    navigator.mediaDevices?.addEventListener?.('devicechange', refreshDevices);

    return () => {
      cancelled = true;
      navigator.mediaDevices?.removeEventListener?.('devicechange', refreshDevices);
      if (trackReaderRef.current) {
        trackReaderRef.current.cancel().catch(() => null);
        trackReaderRef.current = null;
      }
      if (landmarkerRef.current) {
        landmarkerRef.current.landmarker.close();
        landmarkerRef.current = null;
      }
      if (videoUrlRef.current) {
        URL.revokeObjectURL(videoUrlRef.current);
      }
    };
  }, []);

  const drawOverlay = useCallback((width, height, polygons, mirrored) => {
    const canvas = overlayCanvasRef.current;
    if (!canvas) return;
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.clearRect(0, 0, width, height);
    if (!polygons) {
      ctx.save();
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.45)';
      ctx.lineWidth = 2;
      ctx.setLineDash([8, 6]);
      ctx.beginPath();
      ctx.ellipse(width / 2, height * 0.48, width * 0.22, height * 0.34, 0, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
      return;
    }

    if (!showRoisRef.current) return;

    for (const name of ['forehead', 'leftCheek', 'rightCheek']) {
      const poly = polygons[name];
      if (!poly || poly.length < 3) continue;
      ctx.save();
      ctx.beginPath();
      for (let i = 0; i < poly.length; i += 1) {
        const x = mirrored ? width - poly[i].x : poly[i].x;
        const y = poly[i].y;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.closePath();
      ctx.strokeStyle = ROI_COLORS[name];
      ctx.lineWidth = 2;
      ctx.fillStyle =
        name === 'forehead'
          ? 'rgba(52, 211, 153, 0.14)'
          : name === 'leftCheek'
            ? 'rgba(56, 189, 248, 0.14)'
            : 'rgba(167, 139, 250, 0.14)';
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    }
  }, []);

  /**
   * Shared per-frame processor: detects landmarks on <=480px detectCanvas,
   * samples full-resolution (<=1280px) ROI pixels via tight face-bbox getImageData (stride=1).
   */
  const processImageSource = useCallback(
    (source, srcW, srcH, rawTimestampMs, mirrored) => {
      const model = landmarkerRef.current;
      if (!model || !srcW || !srcH) return;

      const timestampMs =
        lastSampleTsRef.current >= 0 && rawTimestampMs <= lastSampleTsRef.current
          ? lastSampleTsRef.current + 1
          : rawTimestampMs;
      lastSampleTsRef.current = timestampMs;

      setAspectRatio((prev) => {
        const next = `${srcW} / ${srcH}`;
        return prev === next ? prev : next;
      });

      const dScale = srcW > 480 ? 480 / srcW : 1;
      const dw = Math.max(160, Math.round(srcW * dScale));
      const dh = Math.max(120, Math.round(srcH * dScale));

      if (!detectCanvasRef.current) {
        detectCanvasRef.current = makeWorkCanvas(dw, dh);
      }
      const detectCanvas = detectCanvasRef.current;
      if (detectCanvas.width !== dw || detectCanvas.height !== dh) {
        detectCanvas.width = dw;
        detectCanvas.height = dh;
      }
      const dCtx = detectCanvas.getContext('2d', { willReadFrequently: true });
      if (!dCtx) return;
      dCtx.drawImage(source, 0, 0, dw, dh);

      const detectTs = Math.max(Math.floor(timestampMs), lastDetectTsRef.current + 1);
      lastDetectTsRef.current = detectTs;

      let rawLandmarks = null;
      try {
        rawLandmarks = model.landmarker.detectForVideo(detectCanvas, detectTs).faceLandmarks?.[0] || null;
      } catch {
        if (model.delegate === 'GPU' && !cpuFallbackAttemptedRef.current) {
          cpuFallbackAttemptedRef.current = true;
          createFaceLandmarker(true)
            .then((cpuRes) => {
              const prev = landmarkerRef.current;
              landmarkerRef.current = cpuRes;
              setDelegateLabel(cpuRes.delegate);
              prev?.landmarker?.close?.();
            })
            .catch(() => null);
        }
        return;
      }

      const rScale = srcW > 640 ? 640 / srcW : 1;
      const rw = Math.max(160, Math.round(srcW * rScale));
      const rh = Math.max(120, Math.round(srcH * rScale));

      if (!rawLandmarks || rawLandmarks.length < 468) {
        prevCentroidRef.current = null;
        smoothedLandmarksRef.current = null;
        drawOverlay(rw, rh, null, mirrored);

        if (sourceModeRef.current === 'camera' && timestampMs - lastDiagCheckTsRef.current >= 400) {
          lastDiagCheckTsRef.current = timestampMs;
          const diag = analyzeFrameSignal(dCtx.getImageData(0, 0, dw, dh), prevDiagSampleRef.current);
          prevDiagSampleRef.current = diag.samples;
          if (diag.isStaticPlaceholder) {
            staticFrameStreakRef.current += 1;
            if (staticFrameStreakRef.current >= 5) {
              const activeLabel = activeTrackLabelRef.current;
              const currentId = selectedDeviceIdRef.current;
              const altDevice =
                pickPreferredPhysicalCamera(
                  devicesRef.current.filter((d) => d.deviceId !== currentId),
                  facingModeRef.current
                ) ||
                devicesRef.current.find((d) => d.deviceId && d.deviceId !== currentId && !isVirtualCameraLabel(d.label)) ||
                null;
              const isVirtual = isVirtualCameraLabel(activeLabel);
              const reasonText = diag.isCoveredDark
                ? `Camera "${activeLabel || 'Active camera'}" appears dark or covered (no face visible).`
                : isVirtual
                  ? `Virtual camera "${activeLabel || 'Camo'}" is showing a disconnected grey placeholder instead of live video.`
                  : `Camera "${activeLabel || 'Active camera'}" is outputting a static grey placeholder with no visible face.`;
              setPlaceholderNotice({
                message: altDevice
                  ? `${reasonText} Switch to your physical camera (${altDevice.label || 'Webcam'}).`
                  : `${reasonText} Open Camera Source above, uncover your webcam, or connect your phone in Camo.`,
                altDevice
              });
            }
          } else {
            staticFrameStreakRef.current = 0;
            setPlaceholderNotice((prev) => (prev ? null : prev));
          }
        }

        onFrameSample({
          timestampMs,
          forehead: null,
          leftCheek: null,
          rightCheek: null,
          motionScore: 0,
          faceDetected: false,
          rescanJump: false
        });
        return;
      }

      const landmarks = smoothLandmarks(rawLandmarks, smoothedLandmarksRef.current);
      smoothedLandmarksRef.current = landmarks;

      if (staticFrameStreakRef.current > 0) {
        staticFrameStreakRef.current = 0;
        setPlaceholderNotice(null);
      }

      if (!roiCanvasRef.current) {
        roiCanvasRef.current = makeWorkCanvas(rw, rh);
      }
      const roiCanvas = roiCanvasRef.current;
      if (roiCanvas.width !== rw || roiCanvas.height !== rh) {
        roiCanvas.width = rw;
        roiCanvas.height = rh;
      }
      const rCtx = roiCanvas.getContext('2d', { willReadFrequently: true });
      if (!rCtx) return;
      rCtx.drawImage(source, 0, 0, rw, rh);

      // Read back only the tight face bounding box around forehead + cheeks (5-8x less bandwidth)
      const bounds = computeFaceRoiBounds(landmarks, rw, rh, 12);
      const faceImageData = rCtx.getImageData(bounds.x, bounds.y, bounds.width, bounds.height);

      const roiData = extractRoisFromLandmarks(landmarks, faceImageData, prevCentroidRef.current, {
        x: bounds.x,
        y: bounds.y,
        fullWidth: rw,
        fullHeight: rh
      });

      const rescanJump = !prevCentroidRef.current;
      prevCentroidRef.current = roiData.centroid;
      drawOverlay(rw, rh, roiData.polygons, mirrored);

      onFrameSample({
        timestampMs,
        forehead: roiData.samples.forehead,
        leftCheek: roiData.samples.leftCheek,
        rightCheek: roiData.samples.rightCheek,
        motionScore: roiData.motionScore,
        faceDetected: true,
        rescanJump
      });

      if (neuralLoadedRef.current && onNeuralCrop) {
        const { w: cw, h: ch } = neuralDimsRef.current;
        if (!cropCanvasRef.current) {
          cropCanvasRef.current = makeWorkCanvas(cw, ch);
        }
        const cropCanvas = cropCanvasRef.current;
        if (cropCanvas.width !== cw || cropCanvas.height !== ch) {
          cropCanvas.width = cw;
          cropCanvas.height = ch;
        }
        const cCtx = cropCanvas.getContext('2d', { willReadFrequently: true });
        if (cCtx) {
          cCtx.drawImage(roiCanvas, bounds.x, bounds.y, bounds.width, bounds.height, 0, 0, cw, ch);
          onNeuralCrop(cCtx.getImageData(0, 0, cw, ch), timestampMs);
        }
      }
    },
    [drawOverlay, onFrameSample, onNeuralCrop]
  );

  const startProcessingLoop = useCallback(
    (mirrored, activeMode = sourceModeRef.current, track = null) => {
      const token = ++loopTokenRef.current;
      const video = videoRef.current;
      if (!video) return;

      let lastRawMediaMs = 0;
      let loopOffsetMs = 0;

      const computeVideoTs = (now, mediaSec) => {
        if (activeMode !== 'video' || !mediaSec || mediaSec <= 0) return now;
        const rawMs = mediaSec * 1000;
        if (rawMs < lastRawMediaMs - 400) {
          // Video looped back to 0: keep timestamps strictly monotonic
          loopOffsetMs += lastRawMediaMs + 33.33;
        }
        lastRawMediaMs = rawMs;
        return loopOffsetMs + rawMs;
      };

      const startVideoElementLoop = () => {
        if (token !== loopTokenRef.current) return;
        const vid = videoRef.current;
        if (!vid) return;

        if (typeof vid.requestVideoFrameCallback === 'function') {
          setCapturePathLabel('VideoFrameCB');
          const onVideoFrame = (now, meta) => {
            if (token !== loopTokenRef.current) return;
            const currentVid = videoRef.current;
            if (currentVid && !currentVid.paused && !currentVid.ended && currentVid.readyState >= 2) {
              const ts = computeVideoTs(now, meta?.mediaTime);
              processImageSource(currentVid, currentVid.videoWidth || 640, currentVid.videoHeight || 480, ts, mirrored);
            }
            currentVid?.requestVideoFrameCallback(onVideoFrame);
          };
          vid.requestVideoFrameCallback(onVideoFrame);
        } else {
          setCapturePathLabel('RAF');
          const onRaf = (now) => {
            if (token !== loopTokenRef.current) return;
            const currentVid = videoRef.current;
            if (currentVid && !currentVid.paused && !currentVid.ended && currentVid.readyState >= 2) {
              const ts = computeVideoTs(now, currentVid.currentTime);
              processImageSource(
                currentVid,
                currentVid.videoWidth || 640,
                currentVid.videoHeight || 480,
                ts,
                mirrored
              );
            }
            requestAnimationFrame(onRaf);
          };
          requestAnimationFrame(onRaf);
        }
      };

      // Prefer requestVideoFrameCallback for compositor-paced capture without track backpressure;
      // falls back to MediaStreamTrackProcessor / rAF when unsupported.
      if (typeof video.requestVideoFrameCallback === 'function' || activeMode === 'video' || !track) {
        startVideoElementLoop();
        return;
      }

      if (
        activeMode === 'camera' &&
        track &&
        typeof window !== 'undefined' &&
        typeof window.MediaStreamTrackProcessor === 'function'
      ) {
        try {
          const processor = new window.MediaStreamTrackProcessor({ track });
          const reader = processor.readable.getReader();
          trackReaderRef.current = reader;
          setCapturePathLabel('TrackProcessor');

          let baseFrameTsUs = null;
          let basePerfMs = null;

          (async () => {
            while (token === loopTokenRef.current) {
              const { value: frame, done } = await reader.read();
              if (done || !frame) break;
              try {
                if (token !== loopTokenRef.current) break;
                const vw = frame.displayWidth || frame.codedWidth || video.videoWidth || 640;
                const vh = frame.displayHeight || frame.codedHeight || video.videoHeight || 480;
                let tsMs;
                if (typeof frame.timestamp === 'number' && Number.isFinite(frame.timestamp)) {
                  if (baseFrameTsUs === null) {
                    baseFrameTsUs = frame.timestamp;
                    basePerfMs = performance.now();
                  }
                  tsMs = basePerfMs + (frame.timestamp - baseFrameTsUs) / 1000;
                } else {
                  tsMs = performance.now();
                }
                processImageSource(frame, vw, vh, tsMs, mirrored);
              } finally {
                frame.close();
              }
            }
          })().catch(() => {
            if (token === loopTokenRef.current) {
              trackReaderRef.current = null;
              startVideoElementLoop();
            }
          });
          return;
        } catch {
          // Fall through to VideoFrameCB / RAF below
        }
      }

      startVideoElementLoop();
    },
    [processImageSource]
  );

  const openCameraStream = useCallback(async (mode, targetDeviceId) => {
    const primaryConstraints = targetDeviceId
      ? {
          deviceId: { exact: targetDeviceId },
          width: { ideal: 640 },
          height: { ideal: 480 },
          frameRate: { ideal: 30, min: 15 }
        }
      : {
          facingMode: { ideal: mode },
          width: { ideal: 640 },
          height: { ideal: 480 },
          frameRate: { ideal: 30, min: 15 }
        };

    try {
      return await navigator.mediaDevices.getUserMedia({ audio: false, video: primaryConstraints });
    } catch (firstErr) {
      if (firstErr?.name === 'OverconstrainedError' || firstErr?.name === 'NotFoundError') {
        if (targetDeviceId) setSelectedDeviceId('');
        return navigator.mediaDevices.getUserMedia({
          audio: false,
          video: {
            facingMode: { ideal: mode },
            width: { ideal: 640 },
            height: { ideal: 480 },
            frameRate: { ideal: 30 }
          }
        });
      }
      throw firstErr;
    }
  }, []);

  const startCamera = useCallback(
    async (mode = facingMode, deviceId = selectedDeviceId, options = {}) => {
      const { userSelected = false } = options;
      setErrorMsg(null);
      stopStream();
      onResetSession();

      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        setErrorMsg(
          window.isSecureContext
            ? 'Camera API is unavailable in this browser.'
            : 'Mobile camera access requires HTTPS (run `npm run dev:mobile`) or localhost.'
        );
        return;
      }

      try {
        const autoPreferred =
          !userSelected && !deviceId ? pickPreferredPhysicalCamera(devicesRef.current, mode) : null;
        const requestedDeviceId = deviceId || autoPreferred?.deviceId || '';

        let stream = await openCameraStream(mode, requestedDeviceId);
        let track = stream.getVideoTracks()[0];
        const updatedDevices = await refreshDevices();

        // If Windows/Chrome defaulted to a virtual (Camo) or IR camera before labels existed,
        // automatically switch to a physical RGB webcam when one is available.
        if (
          !userSelected &&
          !requestedDeviceId &&
          track &&
          (isVirtualCameraLabel(track.label) || isInfraredCameraLabel(track.label))
        ) {
          const betterCam = pickPreferredPhysicalCamera(updatedDevices, mode);
          const currentId = track.getSettings?.().deviceId;
          if (betterCam && betterCam.deviceId !== currentId) {
            for (const t of stream.getTracks()) t.stop();
            stream = await openCameraStream(mode, betterCam.deviceId);
            track = stream.getVideoTracks()[0];
          }
        }

        streamRef.current = stream;
        activeTrackLabelRef.current = track?.label || '';

        const activeId = track?.getSettings?.().deviceId;
        if (activeId && activeId !== selectedDeviceIdRef.current) {
          selectedDeviceIdRef.current = activeId;
          setSelectedDeviceId(activeId);
        }

        if (track && typeof track.getCapabilities === 'function') {
          const caps = track.getCapabilities();
          setAeSupported(
            Boolean(caps.exposureMode?.includes('manual') || caps.whiteBalanceMode?.includes('manual'))
          );
        }

        const video = videoRef.current;
        if (!video) return;
        video.srcObject = stream;
        video.muted = true;
        video.playsInline = true;
        await video.play();
        setIsStreaming(true);
        startProcessingLoop(mode === 'user', 'camera', track);
      } catch (err) {
        setErrorMsg(
          err instanceof Error ? `Camera permission or startup failed: ${err.message}` : 'Unable to access camera.'
        );
      }
    },
    [facingMode, selectedDeviceId, onResetSession, openCameraStream, refreshDevices, startProcessingLoop, stopStream]
  );

  const toggleAeLock = async () => {
    const track = streamRef.current?.getVideoTracks()[0];
    if (!track) return;
    const next = !aeLocked;
    try {
      await track.applyConstraints({
        advanced: [
          {
            exposureMode: next ? 'manual' : 'continuous',
            whiteBalanceMode: next ? 'manual' : 'continuous'
          }
        ]
      });
      setAeLocked(next);
    } catch {
      setAeSupported(false);
    }
  };

  const handleFlipCamera = () => {
    const nextMode = facingMode === 'user' ? 'environment' : 'user';
    setFacingMode(nextMode);
    facingModeRef.current = nextMode;
    selectedDeviceIdRef.current = '';
    setSelectedDeviceId('');
    if (isStreaming && sourceMode === 'camera') {
      startCamera(nextMode, '', { userSelected: false });
    }
  };

  const handleSelectDevice = (e) => {
    const nextId = e.target.value;
    selectedDeviceIdRef.current = nextId;
    setSelectedDeviceId(nextId);
    if (isStreaming && sourceMode === 'camera') {
      startCamera(facingMode, nextId, { userSelected: Boolean(nextId) });
    }
  };

  const handleVideoFile = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    stopStream();
    onResetSession();
    onSourceModeChange('video');
    sourceModeRef.current = 'video';
    if (videoUrlRef.current) URL.revokeObjectURL(videoUrlRef.current);

    const url = URL.createObjectURL(file);
    videoUrlRef.current = url;
    setVideoFileName(file.name);
    setErrorMsg(null);

    const video = videoRef.current;
    if (video) {
      video.srcObject = null;
      video.src = url;
      video.loop = true;
      video.muted = true;
      video.playsInline = true;
      video
        .play()
        .then(() => {
          setIsStreaming(true);
          startProcessingLoop(false, 'video', null);
        })
        .catch((err) => {
          setErrorMsg(err instanceof Error ? `Could not play video: ${err.message}` : 'Video error');
        });
    }
  };

  const togglePlayPause = () => {
    const video = videoRef.current;
    if (sourceMode === 'camera') {
      if (isStreaming) stopStream();
      else startCamera(facingMode, selectedDeviceId);
    } else if (video && video.src) {
      if (isStreaming) {
        loopTokenRef.current += 1;
        video.pause();
        setIsStreaming(false);
      } else {
        video.play().then(() => {
          setIsStreaming(true);
          startProcessingLoop(false, 'video', null);
        });
      }
    }
  };

  const isMirrored = sourceMode === 'camera' && facingMode === 'user';
  const statusPillClass =
    trackingState === 'locked'
      ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
      : trackingState === 'hold_still' || trackingState === 'low_light'
        ? 'border-amber-500/40 bg-amber-500/15 text-amber-300'
        : 'border-slate-700 bg-slate-900/80 text-slate-300';

  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-slate-800/80 bg-slate-900/70 p-4 backdrop-blur">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 rounded-xl bg-slate-950/80 p-1">
          <button
            type="button"
            onClick={() => {
              if (sourceMode !== 'camera') {
                stopStream();
                onSourceModeChange('camera');
              }
            }}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              sourceMode === 'camera' ? 'bg-emerald-500 text-slate-950' : 'text-slate-300 hover:text-white'
            }`}
          >
            <Camera className="h-3.5 w-3.5" />
            Live Camera
          </button>

          <label
            className={`flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              sourceMode === 'video' ? 'bg-emerald-500 text-slate-950' : 'text-slate-300 hover:text-white'
            }`}
          >
            <FileVideo className="h-3.5 w-3.5" />
            {videoFileName ? 'Replace Video' : 'Analyze Video'}
            <input type="file" accept="video/*" onChange={handleVideoFile} className="hidden" />
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 text-xs text-slate-400">
          {capturePathLabel && (
            <span className="rounded-full border border-slate-700 bg-slate-950/80 px-2 py-0.5 text-[11px] font-medium text-sky-300">
              {capturePathLabel}
            </span>
          )}
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-medium ${
              modelState === 'ready'
                ? 'bg-emerald-500/10 text-emerald-300'
                : modelState === 'error'
                  ? 'bg-rose-500/10 text-rose-300'
                  : 'bg-sky-500/10 text-sky-300'
            }`}
          >
            <span className="h-1.5 w-1.5 rounded-full bg-current" />
            {modelState === 'ready'
              ? `FaceMesh (${delegateLabel})`
              : modelState === 'error'
                ? 'Model Error'
                : 'Loading FaceMesh...'}
          </span>
        </div>
      </div>

      {sourceMode === 'camera' && devices.length > 0 && (
        <div className="flex items-center gap-2">
          <label htmlFor="camera-device-select" className="shrink-0 text-[11px] font-medium text-slate-400">
            Camera Source:
          </label>
          <select
            id="camera-device-select"
            value={selectedDeviceId}
            onChange={handleSelectDevice}
            className="w-full rounded-lg border border-slate-700 bg-slate-950/90 px-2.5 py-1.5 text-xs text-slate-200 focus:border-emerald-500 focus:outline-none"
          >
            <option value="">Default ({facingMode === 'user' ? 'Front' : 'Rear'}) Camera</option>
            {devices.map((dev, idx) => (
              <option key={dev.deviceId} value={dev.deviceId}>
                {dev.label || `Camera ${idx + 1}`}
              </option>
            ))}
          </select>
        </div>
      )}

      <div
        style={{ aspectRatio }}
        className="relative max-h-[65vh] w-full overflow-hidden rounded-xl border border-slate-800 bg-slate-950"
      >
        <video
          ref={videoRef}
          playsInline
          muted
          className={`h-full w-full object-cover transition duration-300 ${isMirrored ? '-scale-x-100' : ''} ${
            isBlurred ? 'blur-lg' : ''
          }`}
        />
        <canvas ref={overlayCanvasRef} className="pointer-events-none absolute inset-0 h-full w-full object-cover" />

        {!isStreaming && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-slate-950/75 p-6 text-center backdrop-blur-sm">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-emerald-500/20 text-emerald-400">
              <Camera className="h-6 w-6" />
            </div>
            <div>
              <p className="text-sm font-semibold text-white">
                {sourceMode === 'camera'
                  ? 'Ready for Touchless Heart Rate Scan'
                  : videoFileName
                    ? `Paused: ${videoFileName}`
                    : 'Select a face video file to analyze'}
              </p>
              <p className="mt-1 max-w-xs text-xs text-slate-400">
                Center your forehead and cheeks in even light. Measurement begins after 5 seconds and refines with
                sRGB-linearized multi-ROI tracking.
              </p>
            </div>
            <button
              type="button"
              disabled={modelState !== 'ready'}
              onClick={() => (sourceMode === 'camera' ? startCamera(facingMode, selectedDeviceId) : togglePlayPause())}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-semibold text-slate-950 shadow-lg shadow-emerald-500/20 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Play className="h-4 w-4 fill-current" />
              {sourceMode === 'camera' ? 'Start Camera Scan' : 'Resume Video'}
            </button>
          </div>
        )}

        {isStreaming && (
          <div className="pointer-events-none absolute inset-x-3 top-3 flex items-center justify-between gap-2">
            <span className={`rounded-full border px-3 py-1 text-xs font-medium backdrop-blur-md ${statusPillClass}`}>
              {statusMessage}
            </span>
            {bufferProgress < 1 && (
              <span className="rounded-full border border-slate-700 bg-slate-950/80 px-2.5 py-1 text-xs font-semibold text-sky-300 tabular-nums backdrop-blur-md">
                {Math.round(bufferProgress * 100)}%
              </span>
            )}
          </div>
        )}

        {isStreaming && showRois && (
          <div className="pointer-events-none absolute inset-x-3 bottom-3 flex flex-wrap gap-1.5">
            <span className="rounded-md bg-slate-950/80 px-2 py-0.5 text-[11px] font-medium text-emerald-300 tabular-nums backdrop-blur">
              Forehead {roiQualities.forehead}%
            </span>
            <span className="rounded-md bg-slate-950/80 px-2 py-0.5 text-[11px] font-medium text-sky-300 tabular-nums backdrop-blur">
              L Cheek {roiQualities.leftCheek}%
            </span>
            <span className="rounded-md bg-slate-950/80 px-2 py-0.5 text-[11px] font-medium text-violet-300 tabular-nums backdrop-blur">
              R Cheek {roiQualities.rightCheek}%
            </span>
          </div>
        )}
      </div>

      {placeholderNotice && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-200">
          <span>{placeholderNotice.message}</span>
          {placeholderNotice.altDevice && (
            <button
              type="button"
              onClick={() => {
                const targetId = placeholderNotice.altDevice.deviceId;
                selectedDeviceIdRef.current = targetId;
                setSelectedDeviceId(targetId);
                startCamera(facingMode, targetId, { userSelected: true });
              }}
              className="shrink-0 rounded-lg bg-amber-400 px-3 py-1 text-xs font-semibold text-slate-950 transition hover:bg-amber-300"
            >
              Switch to {placeholderNotice.altDevice.label || 'Webcam'}
            </button>
          )}
        </div>
      )}

      {errorMsg && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-200">
          {errorMsg}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={modelState !== 'ready'}
          onClick={togglePlayPause}
          className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
            isStreaming
              ? 'bg-rose-500/15 text-rose-300 hover:bg-rose-500/25'
              : 'bg-emerald-500 text-slate-950 hover:bg-emerald-400'
          } disabled:opacity-50`}
        >
          {isStreaming ? (
            <>
              <Pause className="h-3.5 w-3.5" />
              Pause
            </>
          ) : (
            <>
              <Play className="h-3.5 w-3.5" />
              Start
            </>
          )}
        </button>

        {sourceMode === 'camera' && (
          <button
            type="button"
            onClick={handleFlipCamera}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800/80 px-3 py-2 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
            title="Switch front/rear camera"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            {facingMode === 'user' ? 'Front' : 'Rear'}
          </button>
        )}

        <button
          type="button"
          onClick={() => setShowRois((v) => !v)}
          className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium transition ${
            showRois
              ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
              : 'border-slate-700 bg-slate-800/80 text-slate-300'
          }`}
        >
          <ScanFace className="h-3.5 w-3.5" />
          ROIs
        </button>

        <button
          type="button"
          onClick={() => setIsBlurred((v) => !v)}
          className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium transition ${
            isBlurred
              ? 'border-sky-500/40 bg-sky-500/10 text-sky-300'
              : 'border-slate-700 bg-slate-800/80 text-slate-300'
          }`}
          title="Blur video display (measurement continues accurately)"
        >
          {isBlurred ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
          Blur
        </button>

        {aeSupported && (
          <button
            type="button"
            onClick={() => void toggleAeLock()}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium transition ${
              aeLocked
                ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                : 'border-slate-700 bg-slate-800/80 text-slate-300'
            }`}
            title="Lock camera auto-exposure & white balance for higher rPPG accuracy"
          >
            {aeLocked ? <Lock className="h-3.5 w-3.5" /> : <Unlock className="h-3.5 w-3.5" />}
            AE Lock
          </button>
        )}

        <label
          className={`inline-flex cursor-pointer items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium transition ${
            neuralStatus?.loaded
              ? 'border-violet-500/40 bg-violet-500/15 text-violet-300'
              : 'border-slate-700 bg-slate-800/80 text-slate-300 hover:bg-slate-700'
          }`}
          title="Load optional EfficientPhys / PhysNet ONNX model for WebGPU neural inference"
        >
          {neuralStatus?.loaded ? <Cpu className="h-3.5 w-3.5" /> : <Upload className="h-3.5 w-3.5" />}
          {neuralStatus?.loaded
            ? `ONNX (${neuralStatus.backend.toUpperCase()})`
            : `Load ONNX (${neuralStatus?.runtimeLabel || 'WebGPU'})`}
          <input
            type="file"
            accept=".onnx"
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = '';
              if (f && onLoadNeuralModel) onLoadNeuralModel(f);
            }}
            className="hidden"
          />
        </label>
      </div>
    </div>
  );
}
