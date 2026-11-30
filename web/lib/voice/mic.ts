"use client";

/** One open microphone. A call keeps it for its whole length, including while the assistant speaks. */
export interface Mic {
  rate: number;
  subscribe(listener: (block: Float32Array) => void): () => void;
  close(): void;
}

let muted = false;
const tracks = new Set<MediaStreamTrack>();

/** Mute really silences the microphone, on every open stream. */
export function setMuted(next: boolean): void {
  muted = next;
  tracks.forEach((track) => (track.enabled = !next));
}
export const isMuted = () => muted;

export async function openMic(): Promise<Mic> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  stream.getTracks().forEach((track) => {
    track.enabled = !muted;
    tracks.add(track);
  });
  const stopTracks = () =>
    stream.getTracks().forEach((track) => {
      track.stop();
      tracks.delete(track);
    });
  let context: AudioContext | undefined;
  try {
    context = new AudioContext();
    await context.audioWorklet.addModule("/pcm-capture-worklet.js");
    await context.resume();
    const node = new AudioWorkletNode(context, "pcm-capture");
    const listeners = new Set<(block: Float32Array) => void>();
    node.port.onmessage = ({ data }: MessageEvent<Float32Array>) => {
      for (const listener of [...listeners]) listener(data);
    };
    context.createMediaStreamSource(stream).connect(node);
    // The processor writes no output, so this is silent; it keeps the node running.
    node.connect(context.destination);
    const opened = context;
    return {
      rate: opened.sampleRate,
      subscribe(listener) {
        listeners.add(listener);
        return () => listeners.delete(listener);
      },
      close() {
        listeners.clear();
        stopTracks();
        if (opened.state !== "closed") void opened.close();
      },
    };
  } catch (error) {
    stopTracks();
    if (context && context.state !== "closed") void context.close();
    throw error;
  }
}
