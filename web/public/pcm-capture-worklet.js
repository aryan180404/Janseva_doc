// Hands microphone samples to the page in blocks of 2048 (first channel only).
class PcmCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.block = new Float32Array(2048);
    this.used = 0;
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0];
    if (!channel) return true;
    for (let i = 0; i < channel.length; i += 1) {
      this.block[this.used++] = channel[i];
      if (this.used === this.block.length) {
        this.port.postMessage(this.block.slice(0));
        this.used = 0;
      }
    }
    return true;
  }
}

registerProcessor("pcm-capture", PcmCapture);
