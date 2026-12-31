import http from 'node:http';
import crypto from 'node:crypto';

const LOOPBACK_HOSTS = new Set(['127.0.0.1', 'localhost', '::1', '[::1]']);

/**
 * Minimal RFC 6455 WebSocket client with FIN/continuation frame reassembly
 * and close/error propagation.
 */
export function openWsClient(wsUrl) {
  return new Promise((resolve, reject) => {
    let u;
    try {
      u = new URL(wsUrl);
    } catch (err) {
      return reject(new Error(`Invalid WebSocket URL: ${wsUrl}`));
    }
    if (!LOOPBACK_HOSTS.has(u.hostname.toLowerCase())) {
      return reject(new Error(`Refusing non-loopback CDP WebSocket host: ${u.hostname}`));
    }
    const key = crypto.randomBytes(16).toString('base64');
    const req = http.request({
      host: u.hostname,
      port: Number(u.port),
      path: u.pathname + u.search,
      headers: {
        Connection: 'Upgrade',
        Upgrade: 'websocket',
        'Sec-WebSocket-Key': key,
        'Sec-WebSocket-Version': '13',
      },
    });
    const listeners = new Set();
    const closeListeners = new Set();
    let socketRef = null;
    let buf = Buffer.alloc(0);
    let fragChunks = [];
    let fragOpcode = 0;
    let closed = false;

    const notifyClose = (reason) => {
      if (closed) return;
      closed = true;
      for (const fn of closeListeners) fn(reason);
    };

    const parseFrames = () => {
      while (buf.length >= 2) {
        const fin = (buf[0] & 0x80) !== 0;
        const opcode = buf[0] & 0x0f;
        const masked = (buf[1] & 0x80) !== 0;
        let len = buf[1] & 0x7f;
        let offset = 2;
        if (len === 126) {
          if (buf.length < 4) return;
          len = buf.readUInt16BE(2);
          offset = 4;
        } else if (len === 127) {
          if (buf.length < 10) return;
          len = Number(buf.readBigUInt64BE(2));
          offset = 10;
        }
        const maskLen = masked ? 4 : 0;
        if (buf.length < offset + maskLen + len) return;
        let payload = buf.subarray(offset + maskLen, offset + maskLen + len);
        if (masked) {
          const mask = buf.subarray(offset, offset + 4);
          payload = Buffer.from(payload);
          for (let i = 0; i < payload.length; i++) payload[i] ^= mask[i % 4];
        }
        buf = buf.subarray(offset + maskLen + len);

        if (opcode === 0x8) {
          socketRef?.end();
          notifyClose(new Error('WebSocket closed by peer'));
        } else if (opcode === 0x9) {
          sendFrame(payload, 0xA);
        } else if (opcode === 0xA) {
          // Pong frame; ignore.
        } else if (opcode === 0x1 || opcode === 0x2) {
          if (fin) {
            const text = payload.toString('utf8');
            for (const fn of listeners) fn(text);
          } else {
            fragOpcode = opcode;
            fragChunks = [Buffer.from(payload)];
          }
        } else if (opcode === 0x0 && fragOpcode) {
          fragChunks.push(Buffer.from(payload));
          if (fin) {
            const text = Buffer.concat(fragChunks).toString('utf8');
            fragChunks = [];
            fragOpcode = 0;
            for (const fn of listeners) fn(text);
          }
        }
      }
    };

    function sendFrame(data, opcode = 0x1) {
      if (!socketRef || closed) return;
      const payload = Buffer.isBuffer(data) ? data : Buffer.from(data);
      const mask = crypto.randomBytes(4);
      let header;
      if (payload.length < 126) {
        header = Buffer.alloc(6);
        header[0] = 0x80 | opcode;
        header[1] = 0x80 | payload.length;
        mask.copy(header, 2);
      } else if (payload.length < 65536) {
        header = Buffer.alloc(8);
        header[0] = 0x80 | opcode;
        header[1] = 0x80 | 126;
        header.writeUInt16BE(payload.length, 2);
        mask.copy(header, 4);
      } else {
        header = Buffer.alloc(14);
        header[0] = 0x80 | opcode;
        header[1] = 0x80 | 127;
        header.writeBigUInt64BE(BigInt(payload.length), 2);
        mask.copy(header, 10);
      }
      const masked = Buffer.allocUnsafe(payload.length);
      for (let i = 0; i < payload.length; i++) masked[i] = payload[i] ^ mask[i % 4];
      socketRef.write(Buffer.concat([header, masked]));
    }

    req.on('upgrade', (_res, socket) => {
      socketRef = socket;
      socket.on('data', (chunk) => {
        buf = Buffer.concat([buf, chunk]);
        parseFrames();
      });
      socket.on('error', (err) => notifyClose(err));
      socket.on('close', () => notifyClose(new Error('WebSocket connection closed')));
      resolve({
        send: (str) => sendFrame(str, 0x1),
        onMessage: (fn) => listeners.add(fn),
        onClose: (fn) => closeListeners.add(fn),
        close: () => {
          notifyClose(new Error('WebSocket closed locally'));
          socket.destroy();
        },
      });
    });
    req.on('error', reject);
    req.end();
  });
}

export function createCdpConnection(ws) {
  let nextId = 1;
  const pending = new Map();
  const eventHandlers = new Map();

  ws.onClose((err) => {
    for (const { reject } of pending.values()) reject(err);
    pending.clear();
  });

  ws.onMessage((raw) => {
    let msg;
    try {
      msg = JSON.parse(raw);
    } catch {
      return;
    }
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(msg.error.message));
      else resolve(msg.result);
    } else if (msg.method && eventHandlers.has(msg.method)) {
      for (const h of eventHandlers.get(msg.method)) h(msg.params, msg.sessionId);
    }
  });

  const cdp = (method, params = {}, sessionId = undefined) => new Promise((resolve, reject) => {
    const id = nextId++;
    pending.set(id, { resolve, reject });
    const payload = sessionId ? { id, method, params, sessionId } : { id, method, params };
    ws.send(JSON.stringify(payload));
  });

  const onEvent = (method, fn) => {
    if (!eventHandlers.has(method)) eventHandlers.set(method, []);
    eventHandlers.get(method).push(fn);
  };

  return { cdp, onEvent };
}
