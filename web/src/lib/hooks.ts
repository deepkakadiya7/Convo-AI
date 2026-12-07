import { useCallback, useEffect, useRef, useState } from "react";
import { wsUrl } from "./api";

/** Fetch helper with loading/error state and a reload function. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const fnRef = useRef(fn);
  fnRef.current = fn;

  const reload = useCallback(async () => {
    setLoading(true);
    try {
      setData(await fnRef.current());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { data, error, loading, reload, setData };
}

export type SocketStatus = "connecting" | "open" | "closed";

/** WebSocket with automatic reconnect and keep-alive pings. */
export function useSocket(path: string | null, onMessage: (msg: any) => void) {
  const [status, setStatus] = useState<SocketStatus>("closed");
  const wsRef = useRef<WebSocket | null>(null);
  const handler = useRef(onMessage);
  handler.current = onMessage;

  useEffect(() => {
    if (!path) return;
    let stopped = false;
    let retry = 0;
    let ping: ReturnType<typeof setInterval> | undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const connect = () => {
      setStatus("connecting");
      const ws = new WebSocket(wsUrl(path));
      wsRef.current = ws;
      ws.onopen = () => {
        retry = 0;
        setStatus("open");
        ping = setInterval(() => ws.readyState === 1 && ws.send("{\"type\":\"ping\"}"), 25000);
      };
      ws.onmessage = (e) => {
        try {
          handler.current(JSON.parse(e.data));
        } catch { /* ignore malformed frames */ }
      };
      ws.onclose = (e) => {
        clearInterval(ping);
        setStatus("closed");
        if (e.code === 4401 || e.code === 4404) return; // unauthorized / not found: don't hammer the server
        if (!stopped) timer = setTimeout(connect, Math.min(10000, 800 * 2 ** retry++));
      };
    };
    connect();
    return () => {
      stopped = true;
      clearInterval(ping);
      clearTimeout(timer);
      wsRef.current?.close();
    };
  }, [path]);

  const send = useCallback((msg: unknown) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(msg));
      return true;
    }
    return false;
  }, []);

  return { status, send };
}

// ---- Web Speech API (streaming captions) -------------------------------------------------

interface RecognitionResult { isFinal: boolean; 0: { transcript: string } }
interface RecognitionEvent { resultIndex: number; results: ArrayLike<RecognitionResult> }
interface Recognition {
  lang: string; continuous: boolean; interimResults: boolean;
  onresult: ((e: RecognitionEvent) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void; stop: () => void; abort: () => void;
}
type RecognitionCtor = new () => Recognition;

const recognitionCtor = (): RecognitionCtor | undefined => {
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
};

/**
 * Continuous speech recognition that emits each finalised segment as soon as
 * the recogniser commits it, and restarts itself when the browser ends the
 * session, so a call can be captioned end-to-end.
 */
export function useStreamingSpeech(lang: string, onSegment: (text: string) => void) {
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState<string | null>(null);
  const supported = typeof window !== "undefined" && !!recognitionCtor();
  const recRef = useRef<Recognition | null>(null);
  const wantRef = useRef(false);
  const segRef = useRef(onSegment);
  segRef.current = onSegment;

  const start = useCallback(() => {
    const Ctor = recognitionCtor();
    if (!Ctor) return;
    setError(null);
    wantRef.current = true;
    const run = () => {
      const rec = new Ctor();
      rec.lang = lang;
      rec.continuous = true;
      rec.interimResults = true;
      rec.onresult = (e) => {
        let partial = "";
        for (let i = e.resultIndex; i < e.results.length; i++) {
          const r = e.results[i];
          if (!r) continue;
          if (r.isFinal) {
            const text = r[0].transcript.trim();
            if (text) segRef.current(text);
          } else partial += r[0].transcript;
        }
        setInterim(partial);
      };
      rec.onerror = (e) => {
        if (e.error === "not-allowed" || e.error === "service-not-allowed") {
          wantRef.current = false;
          setError("Microphone access is blocked. Allow the microphone for this site in your browser and try again.");
        } else if (e.error !== "no-speech" && e.error !== "aborted") setError(`Speech recognition error: ${e.error}`);
      };
      rec.onend = () => {
        setInterim("");
        if (wantRef.current) {
          try { run(); } catch { setListening(false); }
        } else setListening(false);
      };
      recRef.current = rec;
      rec.start();
    };
    try {
      run();
      setListening(true);
    } catch {
      setError("Couldn't start the microphone.");
    }
  }, [lang]);

  const stop = useCallback(() => {
    wantRef.current = false;
    recRef.current?.stop();
    setListening(false);
  }, []);

  useEffect(() => () => { wantRef.current = false; recRef.current?.abort(); }, []);

  return { supported, listening, interim, error, start, stop };
}

/** Keyboard shortcut helper: combo like "ctrl+m", "ctrl+/", "alt+e". */
export function useHotkey(combo: string, fn: () => void, enabled = true) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    if (!enabled) return;
    const parts = combo.toLowerCase().split("+");
    const key = parts.pop()!;
    const onKey = (e: KeyboardEvent) => {
      if (parts.includes("ctrl") !== (e.ctrlKey || e.metaKey)) return;
      if (parts.includes("alt") !== e.altKey) return;
      if (parts.includes("shift") !== e.shiftKey) return;
      if (e.key.toLowerCase() !== key) return;
      e.preventDefault();
      ref.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [combo, enabled]);
}

/**
 * Records audio from the microphone and/or a shared browser tab (to capture
 * the customer's side of a softphone / Meet / WhatsApp Web call) in short
 * chunks, sending each chunk for server-side transcription.
 */
export function useChunkedRecorder(onChunk: (blob: Blob) => void, chunkMs = 7000) {
  const [recording, setRecording] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const streams = useRef<MediaStream[]>([]);
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | undefined>(undefined);
  const cb = useRef(onChunk);
  cb.current = onChunk;

  const stop = useCallback(() => {
    clearInterval(timer.current);
    if (recorder.current?.state === "recording") recorder.current.stop();
    streams.current.forEach((s) => s.getTracks().forEach((t) => t.stop()));
    streams.current = [];
    setRecording(false);
  }, []);

  const start = useCallback(async (source: "tab" | "mic") => {
    setError(null);
    try {
      const stream = source === "tab"
        ? await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true })
        : await navigator.mediaDevices.getUserMedia({ audio: true });
      const audio = stream.getAudioTracks();
      if (!audio.length) {
        stream.getTracks().forEach((t) => t.stop());
        setError("No audio in the shared tab. Tick \"Share tab audio\" when choosing the tab.");
        return;
      }
      streams.current = [stream];
      const audioOnly = new MediaStream(audio);
      const begin = () => {
        const r = new MediaRecorder(audioOnly, { mimeType: MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "" });
        r.ondataavailable = (e) => { if (e.data.size > 2000) cb.current(e.data); };
        r.start();
        recorder.current = r;
      };
      begin();
      // restart the recorder per chunk so every blob is a standalone, decodable file
      timer.current = setInterval(() => {
        if (recorder.current?.state === "recording") recorder.current.stop();
        begin();
      }, chunkMs);
      audio[0]!.onended = stop;
      setRecording(true);
    } catch (e) {
      setError(e instanceof Error && e.name === "NotAllowedError" ? "Permission denied for audio capture." : "Could not start audio capture.");
    }
  }, [chunkMs, stop]);

  useEffect(() => stop, [stop]);
  return { recording, error, start, stop, supported: typeof navigator !== "undefined" && !!navigator.mediaDevices };
}
