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
        ping = setInterval(() => ws.readyState === 1 && ws.send(path.startsWith("/ws/calls") ? '{"type":"ping"}' : "ping"), 25000);
      };
      ws.onmessage = (e) => {
        try {
          handler.current(JSON.parse(e.data));
        } catch { /* ignore malformed frames */ }
      };
      ws.onclose = () => {
        clearInterval(ping);
        setStatus("closed");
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
