/**
 * JADE (Joint Approximate Diagonalization of Eigenmatrices) ICA
 * for blind source separation of 3-channel RGB signals.
 */

export function eigenSymmetric3x3(sym) {
  const A = new Float64Array(sym);
  const V = new Float64Array([1, 0, 0, 0, 1, 0, 0, 0, 1]);

  for (let iter = 0; iter < 50; iter += 1) {
    let p = 0;
    let q = 1;
    let maxOff = Math.abs(A[0 * 3 + 1]);
    if (Math.abs(A[0 * 3 + 2]) > maxOff) {
      p = 0;
      q = 2;
      maxOff = Math.abs(A[0 * 3 + 2]);
    }
    if (Math.abs(A[1 * 3 + 2]) > maxOff) {
      p = 1;
      q = 2;
      maxOff = Math.abs(A[1 * 3 + 2]);
    }
    if (maxOff < 1e-14) break;

    const app = A[p * 3 + p];
    const aqq = A[q * 3 + q];
    const apq = A[p * 3 + q];
    const tau = (aqq - app) / (2 * apq);
    const t =
      tau >= 0
        ? 1 / (tau + Math.sqrt(1 + tau * tau))
        : -1 / (-tau + Math.sqrt(1 + tau * tau));
    const c = 1 / Math.sqrt(1 + t * t);
    const s = t * c;

    A[p * 3 + p] = app - t * apq;
    A[q * 3 + q] = aqq + t * apq;
    A[p * 3 + q] = 0;
    A[q * 3 + p] = 0;

    for (let r = 0; r < 3; r += 1) {
      if (r !== p && r !== q) {
        const arp = A[r * 3 + p];
        const arq = A[r * 3 + q];
        A[r * 3 + p] = c * arp - s * arq;
        A[p * 3 + r] = A[r * 3 + p];
        A[r * 3 + q] = s * arp + c * arq;
        A[q * 3 + r] = A[r * 3 + q];
      }
    }

    for (let r = 0; r < 3; r += 1) {
      const vrp = V[r * 3 + p];
      const vrq = V[r * 3 + q];
      V[r * 3 + p] = c * vrp - s * vrq;
      V[r * 3 + q] = s * vrp + c * vrq;
    }
  }

  const idx = [0, 1, 2];
  const rawVals = [A[0], A[4], A[8]];
  idx.sort((a, b) => rawVals[a] - rawVals[b]);

  const values = new Float64Array(3);
  const vectors = new Float64Array(9);
  for (let col = 0; col < 3; col += 1) {
    const srcCol = idx[col];
    values[col] = rawVals[srcCol];
    for (let row = 0; row < 3; row += 1) {
      vectors[row * 3 + col] = V[row * 3 + srcCol];
    }
  }

  return { values, vectors };
}

export function jadeIca3(ch0, ch1, ch2) {
  const m = 3;
  const T = ch0.length;
  if (T < 8) {
    return [new Float64Array(ch0), new Float64Array(ch1), new Float64Array(ch2)];
  }

  const X = [new Float64Array(ch0), new Float64Array(ch1), new Float64Array(ch2)];
  for (let c = 0; c < m; c += 1) {
    let mean = 0;
    for (let t = 0; t < T; t += 1) mean += X[c][t];
    mean /= T;
    for (let t = 0; t < T; t += 1) X[c][t] -= mean;
  }

  const cov = new Float64Array(9);
  for (let i = 0; i < m; i += 1) {
    for (let j = i; j < m; j += 1) {
      let sum = 0;
      for (let t = 0; t < T; t += 1) {
        sum += X[i][t] * X[j][t];
      }
      cov[i * 3 + j] = sum / T;
      cov[j * 3 + i] = cov[i * 3 + j];
    }
  }

  const eig = eigenSymmetric3x3(cov);
  const B = new Float64Array(9);
  for (let row = 0; row < m; row += 1) {
    const srcCol = m - 1 - row;
    const evalFloor = Math.max(eig.values[srcCol], 1e-10);
    const scale = 1 / Math.sqrt(evalFloor);
    for (let col = 0; col < m; col += 1) {
      B[row * 3 + col] = scale * eig.vectors[col * 3 + srcCol];
    }
  }

  const Wx = [new Float64Array(T), new Float64Array(T), new Float64Array(T)];
  for (let t = 0; t < T; t += 1) {
    const x0 = X[0][t];
    const x1 = X[1][t];
    const x2 = X[2][t];
    Wx[0][t] = B[0] * x0 + B[1] * x1 + B[2] * x2;
    Wx[1][t] = B[3] * x0 + B[4] * x1 + B[5] * x2;
    Wx[2][t] = B[6] * x0 + B[7] * x1 + B[8] * x2;
  }

  const nbcm = (m * (m + 1)) / 2;
  const CM = new Float64Array(m * m * nbcm);
  const stride = m * nbcm;

  let matIdx = 0;
  for (let im = 0; im < m; im += 1) {
    for (let r = 0; r < m; r += 1) {
      for (let c = 0; c < m; c += 1) {
        let sum = 0;
        for (let t = 0; t < T; t += 1) {
          const w2 = Wx[im][t] * Wx[im][t];
          sum += w2 * Wx[r][t] * Wx[c][t];
        }
        let val = sum / T;
        if (r === c) val -= 1;
        if (r === im && c === im) val -= 2;
        CM[r * stride + matIdx * m + c] = val;
      }
    }
    matIdx += 1;

    for (let jm = 0; jm < im; jm += 1) {
      for (let r = 0; r < m; r += 1) {
        for (let c = 0; c < m; c += 1) {
          let sum = 0;
          for (let t = 0; t < T; t += 1) {
            const wij = Wx[im][t] * Wx[jm][t];
            sum += wij * Wx[r][t] * Wx[c][t];
          }
          let val = (Math.SQRT2 * sum) / T;
          if ((r === im && c === jm) || (r === jm && c === im)) {
            val -= 1;
          }
          CM[r * stride + matIdx * m + c] = val;
        }
      }
      matIdx += 1;
    }
  }

  const V = new Float64Array([1, 0, 0, 0, 1, 0, 0, 0, 1]);
  const seuil = 1e-6 / Math.sqrt(T);

  for (let sweep = 0; sweep < 100; sweep += 1) {
    let encore = false;
    for (let p = 0; p < m - 1; p += 1) {
      for (let q = p + 1; q < m; q += 1) {
        let g00 = 0;
        let g11 = 0;
        let g01 = 0;

        for (let k = 0; k < nbcm; k += 1) {
          const ip = k * m + p;
          const iq = k * m + q;
          const d0 = CM[p * stride + ip] - CM[q * stride + iq];
          const d1 = CM[p * stride + iq] + CM[q * stride + ip];
          g00 += d0 * d0;
          g11 += d1 * d1;
          g01 += d0 * d1;
        }

        const ton = g00 - g11;
        const toff = 2 * g01;
        const theta = 0.5 * Math.atan2(toff, ton + Math.sqrt(ton * ton + toff * toff));

        if (Math.abs(theta) > seuil) {
          encore = true;
          const c = Math.cos(theta);
          const s = Math.sin(theta);

          for (let r = 0; r < m; r += 1) {
            const vp = V[r * 3 + p];
            const vq = V[r * 3 + q];
            V[r * 3 + p] = c * vp + s * vq;
            V[r * 3 + q] = -s * vp + c * vq;
          }

          for (let col = 0; col < stride; col += 1) {
            const mp = CM[p * stride + col];
            const mq = CM[q * stride + col];
            CM[p * stride + col] = c * mp + s * mq;
            CM[q * stride + col] = -s * mp + c * mq;
          }

          for (let k = 0; k < nbcm; k += 1) {
            const ip = k * m + p;
            const iq = k * m + q;
            for (let r = 0; r < m; r += 1) {
              const mp = CM[r * stride + ip];
              const mq = CM[r * stride + iq];
              CM[r * stride + ip] = c * mp + s * mq;
              CM[r * stride + iq] = -s * mp + c * mq;
            }
          }
        }
      }
    }
    if (!encore) break;
  }

  const Y0 = new Float64Array(T);
  const Y1 = new Float64Array(T);
  const Y2 = new Float64Array(T);
  for (let t = 0; t < T; t += 1) {
    const w0 = Wx[0][t];
    const w1 = Wx[1][t];
    const w2 = Wx[2][t];
    Y0[t] = V[0] * w0 + V[3] * w1 + V[6] * w2;
    Y1[t] = V[1] * w0 + V[4] * w1 + V[7] * w2;
    Y2[t] = V[2] * w0 + V[5] * w1 + V[8] * w2;
  }

  return [Y0, Y1, Y2];
}
