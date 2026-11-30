"use client";

import { useEffect, useRef, useState } from "react";

/** Takes a photograph with the camera and hands it back as a JPEG file. */
export function PhotoCapture({
  disabled,
  onPhoto,
  documentType = "photograph",
}: {
  disabled: boolean;
  onPhoto: (file: File) => void;
  documentType?: string;
}) {
  // A face is taken with the front camera, a paper document with the back one.
  const facing = documentType === "photograph" ? "user" : "environment";
  const [mode, setMode] = useState<"closed" | "live" | "preview">("closed");
  const [ready, setReady] = useState(false);
  const [photo, setPhoto] = useState<{ file: File; url: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const fallbackRef = useRef<HTMLInputElement>(null);
  const mounted = useRef(false);

  function stopCamera() {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setReady(false);
  }

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);

  useEffect(() => {
    if (mode === "live" && videoRef.current) videoRef.current.srcObject = streamRef.current;
  }, [mode]);

  const url = photo?.url;
  useEffect(
    () => () => {
      if (url) URL.revokeObjectURL(url);
    },
    [url],
  );

  async function open() {
    setError(null);
    setPhoto(null);
    // Without camera access from script, a file input with `capture` opens the camera on phones.
    if (!navigator.mediaDevices?.getUserMedia) {
      fallbackRef.current?.click();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: facing, width: { ideal: 960 }, height: { ideal: 1280 } },
      });
      if (!mounted.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      stopCamera();
      streamRef.current = stream;
      setMode("live");
    } catch {
      setError("The camera could not be opened. Upload a photo file instead.");
    }
  }

  function capture() {
    const video = videoRef.current;
    if (!video?.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d")?.drawImage(video, 0, 0);
    canvas.toBlob(
      (blob) => {
        if (!blob || !mounted.current) return;
        const file = new File([blob], `${documentType}-${Date.now()}.jpg`, { type: "image/jpeg" });
        setPhoto({ file, url: URL.createObjectURL(file) });
        stopCamera();
        setMode("preview");
      },
      "image/jpeg",
      0.9,
    );
  }

  function close() {
    stopCamera();
    setPhoto(null);
    setMode("closed");
  }

  return (
    <div className={mode === "closed" ? "contents" : "basis-full space-y-2"}>
      {mode === "closed" && (
        <button type="button" className="btn" disabled={disabled} onClick={() => void open()}>
          Take photo
        </button>
      )}
      <input
        ref={fallbackRef}
        type="file"
        accept="image/jpeg,image/png"
        capture={facing}
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) onPhoto(file);
        }}
      />
      {mode === "live" && (
        <>
          <video
            ref={videoRef}
            autoPlay
            playsInline
            muted
            aria-label="Camera preview"
            className="max-h-80 w-full max-w-xs rounded-lg bg-black"
            onLoadedMetadata={() => setReady(true)}
          />
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-primary" disabled={!ready} onClick={capture}>
              Capture
            </button>
            <button type="button" className="btn" onClick={close}>
              Cancel
            </button>
          </div>
        </>
      )}
      {mode === "preview" && photo && (
        <>
          {/* A local blob: next/image cannot optimise it. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={photo.url} alt="Photo just taken" className="max-h-80 rounded-lg border border-slate-300" />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="btn btn-primary"
              disabled={disabled}
              onClick={() => {
                onPhoto(photo.file);
                close();
              }}
            >
              Use this photo
            </button>
            <button type="button" className="btn" onClick={() => void open()}>
              Retake
            </button>
            <button type="button" className="btn" onClick={close}>
              Cancel
            </button>
          </div>
        </>
      )}
      {error && (
        <p role="alert" className="alert-error basis-full">
          {error}
        </p>
      )}
    </div>
  );
}
