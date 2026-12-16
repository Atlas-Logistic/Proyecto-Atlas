// Puente de prueba por stdin/stdout. Web Crypto y D1 de los commits originales.
import { createHash, generateKeyPairSync, sign } from "node:crypto";
import { createInterface } from "node:readline";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";

const cargar = ruta => import(pathToFileURL(resolve(process.argv[2], ruta)).href);
const { default: worker } = await cargar("src/worker.js");
const { crearD1, crearR2 } = await cargar("test/d1_sqlite.js");
const { publicKey, privateKey } = generateKeyPairSync("ec", { namedCurve: "prime256v1" });
const { x, y } = publicKey.export({ format: "jwk" });
const punto = Buffer.concat([Buffer.from([4]), Buffer.from(x, "base64url"), Buffer.from(y, "base64url")]);
const env = { DB: crearD1(), DOCUMENTOS_R2: crearR2(), CLOUD_MOTOR_AUTH_SECRET: "t",
  CLOUD_MOTOR_EMPRESA_ID: "empresa-prueba", CLOUD_PROMOCION_P256: punto.toString("base64url") };
const hash = b => createHash("sha256").update(b).digest("hex");
console.log = console.info = console.warn = console.error = () => {};

async function ejecutar(q) {
  if (q.ruta === "autoridad") {
    const { mensaje, descriptor_base64 } = q.body;
    const bytes = Buffer.from(descriptor_base64, "base64");
    const d = JSON.parse(bytes);
    const a = JSON.parse(mensaje);
    if (q.token !== "solo-autoridad" || a[0] !== "ATLAS_PROMOCION_V1" || a.length !== 7 ||
        JSON.stringify(a) !== mensaje || hash(bytes) !== a[5] || d.version !== "v2" ||
        d.motor.commit !== "2".repeat(40) || d.distribucion.sha256 !== q.certificado ||
        d.desktop.paquete_sha256 !== q.paquete || d.nivel_custodia_minimo !== 1) return [403, null];
    const firma = sign("sha256", Buffer.from(mensaje), { key: privateKey, dsaEncoding: "ieee-p1363" });
    return [200, { firma: firma.toString("base64url") }];
  }
  const init = { method: q.method, headers: { authorization: "Bearer " + q.token,
    "content-type": "application/json", ...q.headers },
    body: q.bytes ? Buffer.from(q.bytes, "base64") : JSON.stringify(q.body) };
  const pedir = async () => {
    const r = await worker.fetch(new Request("https://cloud.test" + q.ruta, init), env);
    return [r.status, q.binario && r.ok ? Buffer.from(await r.arrayBuffer()).toString("base64") : await r.json()];
  };
  return q.carrera ? Promise.all([pedir(), pedir()]) : pedir();
}

for await (const linea of createInterface({ input: process.stdin })) {
  const salida = await ejecutar(JSON.parse(linea));
  process.stdout.write(JSON.stringify(salida) + "\n");
}
