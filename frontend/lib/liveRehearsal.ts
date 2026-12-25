import { BASE } from "./api";

export type LiveEvent =
  | { type: "ready" | "interrupted" } | { type: "transcript"; speaker: string; text: string }
  | { type: "session_end"; transcript: string; summary: string | null } | { type: "error"; message: string };

const OUTPUT_RATE = 24_000;

/** One live rehearsal: microphone up, the scene partner's voice down. */
export class LiveRehearsal {
  private socket?: WebSocket;
  private audio?: AudioContext;
  private mic?: MediaStream;
  private playing = new Set<AudioBufferSourceNode>();
  private playUntil = 0;
  private finished = false;

  constructor(private onEvent: (event: LiveEvent) => void) {}

  /** Call from a click: browsers only allow sound after one. */
  async start(sessionId: string, character: string, useMic: boolean) {
    this.audio = new AudioContext();
    await this.audio.resume();
    if (useMic) {
      this.mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
      await this.audio.audioWorklet.addModule("/mic-worklet.js");
    }
    if (this.finished) return this.stop();
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    const socket = new WebSocket(`${scheme}://${location.host}${BASE}/ws/rehearsal/${sessionId}?actor_character=${encodeURIComponent(character)}`);
    socket.binaryType = "arraybuffer";
    this.socket = socket;
    socket.onmessage = ({ data }) => {
      if (data instanceof ArrayBuffer) return this.play(data);
      const event: LiveEvent = JSON.parse(data);
      if (event.type === "ready" && this.mic) this.sendMic();
      if (event.type === "interrupted") this.hush();
      if (event.type === "session_end" || event.type === "error") this.stop();
      this.onEvent(event);
    };
    socket.onclose = () => {
      if (this.finished) return;
      this.stop();
      this.onEvent({ type: "error", message: "The rehearsal connection closed. Start again to continue." });
    };
  }

  say(text: string) {
    this.socket?.send(JSON.stringify({ type: "text", text }));
  }

  /** Ask for the notes. The server answers with session_end. */
  end() {
    this.releaseMic();
    this.hush();
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(JSON.stringify({ type: "end" }));
  }

  stop() {
    this.finished = true;
    this.releaseMic();
    this.hush();
    this.socket?.close();
    if (this.audio && this.audio.state !== "closed") void this.audio.close();
  }

  private releaseMic() {
    this.mic?.getTracks().forEach((track) => track.stop());
    this.mic = undefined;
  }

  private sendMic() {
    const node = new AudioWorkletNode(this.audio!, "mic-worklet", { numberOfOutputs: 0 });
    node.port.onmessage = ({ data }) => {
      if (this.mic && this.socket?.readyState === WebSocket.OPEN) this.socket.send(data);
    };
    this.audio!.createMediaStreamSource(this.mic!).connect(node);
  }

  private play(data: ArrayBuffer) {
    const audio = this.audio!;
    const samples = new Int16Array(data);
    if (!samples.length || audio.state === "closed") return;
    const buffer = audio.createBuffer(1, samples.length, OUTPUT_RATE);
    buffer.copyToChannel(Float32Array.from(samples, (s) => s / 32768), 0);
    const source = audio.createBufferSource();
    source.buffer = buffer;
    source.connect(audio.destination);
    this.playUntil = Math.max(this.playUntil, audio.currentTime + 0.05);
    source.start(this.playUntil);
    this.playUntil += buffer.duration;
    this.playing.add(source);
    source.onended = () => this.playing.delete(source);
  }

  /** The actor spoke over the partner: drop what is still queued. */
  private hush() {
    this.playing.forEach((source) => source.stop());
    this.playing.clear();
    this.playUntil = 0;
  }
}
