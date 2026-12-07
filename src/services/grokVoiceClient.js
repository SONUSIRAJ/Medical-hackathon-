import { apiClient } from './apiClient.js';

/**
 * Grok Realtime Voice Client (wss://api.x.ai/v1/realtime?model=grok-voice-latest).
 * Uses backend-minted ephemeral client secret and backend Qdrant RAG tool calls.
 */
export class GrokVoiceClient {
  constructor({ onStatus, onCaption, onTranscriptTurn, onSpeaking, onError }) {
    this.onStatus = onStatus;
    this.onCaption = onCaption;
    this.onTranscriptTurn = onTranscriptTurn;
    this.onSpeaking = onSpeaking;
    this.onError = onError;
    this.ws = null;
    this.audioContext = null;
    this.micStream = null;
    this.worklet = null;
    this.nextPlayTime = 0;
    this.activeSources = [];
  }

  async start() {
    try {
      this.onStatus('Requesting ephemeral voice session...');
      const sessionData = await apiClient.createVoiceSession();
      if (!sessionData.configured || !sessionData.value) {
        this.onError(
          sessionData.message ||
            'XAI_API_KEY is not configured in .env. Add XAI_API_KEY locally to start live Grok Voice 3.0.'
        );
        return false;
      }

      this.onStatus('Connecting to Grok Realtime Voice...');
      const ws = new WebSocket(sessionData.ws_url, [`xai-client-secret.${sessionData.value}`]);
      this.ws = ws;

      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
      });
      this.micStream = stream;

      const context = new AudioContext({ sampleRate: 24000 });
      this.audioContext = context;
      await context.audioWorklet.addModule('/public/pcm-worklet.js');

      const source = context.createMediaStreamSource(stream);
      const worklet = new AudioWorkletNode(context, 'pcm-processor');
      this.worklet = worklet;

      worklet.port.onmessage = (event) => {
        if (ws.readyState !== WebSocket.OPEN) return;
        const pcm = event.data;
        const bytes = new Uint8Array(pcm.buffer);
        let binary = '';
        for (let i = 0; i < bytes.length; i += 1) {
          binary += String.fromCharCode(bytes[i]);
        }
        ws.send(JSON.stringify({ type: 'input_audio_buffer.append', audio: btoa(binary) }));
      };
      source.connect(worklet);

      ws.onopen = () => {
        ws.send(
          JSON.stringify({
            type: 'session.update',
            session: {
              voice: 'eve',
              instructions: sessionData.instructions,
              turn_detection: { type: 'server_vad' },
              audio: {
                input: { format: { type: 'audio/pcm', rate: 24000 }, transcription: { model: 'grok-transcribe' } },
                output: { format: { type: 'audio/pcm', rate: 24000 } }
              },
              tools: [
                {
                  type: 'function',
                  name: 'search_knowledge',
                  description: "Search the authenticated patient's uploaded medical documents via Qdrant RAG.",
                  parameters: {
                    type: 'object',
                    properties: { query: { type: 'string', description: 'Medical document search query' } },
                    required: ['query']
                  }
                }
              ]
            }
          })
        );
        this.onStatus('Connected (Grok Voice 3.0)');
      };

      let currentAssistantCaption = '';
      ws.onmessage = async (msg) => {
        const event = JSON.parse(msg.data);
        if (event.type === 'conversation.item.input_audio_transcription.updated') {
          this.onCaption(`You: ${event.transcript || ''}`);
        } else if (event.type === 'conversation.item.input_audio_transcription.completed' && event.transcript) {
          this.onTranscriptTurn('user', event.transcript);
        } else if (event.type === 'response.created') {
          currentAssistantCaption = '';
          this.onSpeaking(true);
        } else if (event.type === 'response.output_audio_transcript.delta') {
          currentAssistantCaption += event.delta || '';
          this.onCaption(`Assistant: ${currentAssistantCaption}`);
        } else if (event.type === 'response.output_audio.delta' && event.delta) {
          await this.playAudio(event.delta);
        } else if (event.type === 'response.output_audio.done') {
          this.onSpeaking(false);
        } else if (event.type === 'response.output_audio_transcript.done' && event.transcript) {
          this.onTranscriptTurn('assistant', event.transcript);
        } else if (event.type === 'response.function_call_arguments.done' && event.name === 'search_knowledge') {
          const args = JSON.parse(event.arguments || '{}');
          const ragResult = await apiClient.searchRag(args.query || '');
          ws.send(
            JSON.stringify({
              type: 'conversation.item.create',
              item: { type: 'function_call_output', call_id: event.call_id, output: JSON.stringify(ragResult) }
            })
          );
          ws.send(JSON.stringify({ type: 'response.create' }));
        } else if (event.type === 'error') {
          this.onError(event.error?.message || 'Grok Realtime error');
        }
      };

      ws.onclose = () => {
        this.stop();
      };
      return true;
    } catch (err) {
      this.onError(err.message || 'Voice session failed.');
      this.stop();
      return false;
    }
  }

  async playAudio(base64) {
    const context = this.audioContext;
    if (!context) return;
    const binary = atob(base64);
    const pcm = new Int16Array(binary.length / 2);
    for (let i = 0; i < pcm.length; i += 1) {
      const low = binary.charCodeAt(i * 2);
      const high = binary.charCodeAt(i * 2 + 1);
      pcm[i] = (high << 8) | low;
    }
    const audioBuffer = context.createBuffer(1, pcm.length, 24000);
    const channel = audioBuffer.getChannelData(0);
    for (let i = 0; i < pcm.length; i += 1) {
      channel[i] = pcm[i] / 32768;
    }
    const source = context.createBufferSource();
    source.buffer = audioBuffer;
    source.connect(context.destination);
    const startAt = Math.max(context.currentTime, this.nextPlayTime);
    source.start(startAt);
    this.nextPlayTime = startAt + audioBuffer.duration;
    this.activeSources.push(source);
    source.onended = () => {
      this.activeSources = this.activeSources.filter((s) => s !== source);
    };
  }

  interrupt() {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: 'response.cancel' }));
    }
    this.activeSources.forEach((s) => {
      try {
        s.stop();
      } catch {
        // Ignore already stopped buffer
      }
    });
    this.activeSources = [];
    this.nextPlayTime = 0;
    this.onSpeaking(false);
  }

  stop() {
    this.interrupt();
    this.ws?.close();
    this.ws = null;
    this.micStream?.getTracks().forEach((t) => t.stop());
    this.micStream = null;
    this.worklet?.disconnect();
    this.worklet = null;
    this.audioContext?.close();
    this.audioContext = null;
    this.onStatus('Disconnected');
    this.onSpeaking(false);
  }
}
