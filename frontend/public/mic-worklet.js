// Turns microphone input at any rate into 100 ms chunks of 16 kHz, 16-bit mono PCM.
class MicWorklet extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = sampleRate / 16000;
    this.sum = 0;
    this.count = 0;
    this.position = 0;
    this.out = new Int16Array(1600);
    this.filled = 0;
  }

  process([input]) {
    const samples = input[0];
    if (!samples) return true;
    for (const sample of samples) {
      this.sum += sample;
      this.count += 1;
      this.position += 1;
      if (this.position >= this.step) {
        const value = Math.max(-1, Math.min(1, this.sum / this.count));
        this.out[this.filled++] = value * 32767;
        this.position -= this.step;
        this.sum = this.count = 0;
        if (this.filled === this.out.length) {
          this.port.postMessage(this.out.buffer, [this.out.buffer]);
          this.out = new Int16Array(1600);
          this.filled = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor("mic-worklet", MicWorklet);
