// Servidor HTTPS de PRUEBA para validar_alta_guiada.py: el Worker real
// (<cloud>/src/worker.js) sobre D1/R2 locales en memoria (<cloud>/test/d1_sqlite.js),
// con CLOUD_MOTOR_TOKENS_JSON leído en CADA petición desde un archivo. Así el
// sustituto de `wrangler secret put` (secreto_prueba.py) cambia el secreto en
// caliente, como Cloudflare. Sin wrangler ni Cloudflare. Sólo 127.0.0.1.
//
//   node servidor_secreto.mjs <checkout cloud> <config.json>
//
// config: {env: {...secretos fijos}, archivo_tokens: <ruta>, tls: {cert, key}}.
// Anuncia `LISTO <puerto>`. GET /__prueba/tabla/<t> devuelve filas (sin hashes).
// POST /__prueba/d1 {sql, params}: sustituto local de `wrangler d1 execute` para
// los mecanismos heredados (migrar_usuario_mobile_cloud.py --d1-local); un error
// de D1 (p. ej. un trigger) vuelve como 500 con su mensaje, como wrangler.
import { createServer } from "node:https";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const [cloud, rutaConfig] = process.argv.slice(2);
const config = JSON.parse(readFileSync(rutaConfig, "utf8"));
const { default: worker } = await import(pathToFileURL(join(cloud, "src", "worker.js")).href);
const { crearD1, crearR2 } = await import(pathToFileURL(join(cloud, "test", "d1_sqlite.js")).href);
const DB = crearD1();
const env = { DB, DOCUMENTOS_R2: crearR2(), ...config.env };
Object.defineProperty(env, "CLOUD_MOTOR_TOKENS_JSON", {
  enumerable: true,
  get: () => (existsSync(config.archivo_tokens) ? readFileSync(config.archivo_tokens, "utf8") : undefined),
});
const TABLAS = new Set(["escritores_operativos", "estado_operativo_marca", "estado_operativo_archivos", "mobile_usuarios_cloud",
  "mobile_sesiones", "envios_cloud", "admin_sesiones", "admin_auditoria_mobile"]);
const ctx = { waitUntil() {}, passThroughOnException() {} };

const servidor = createServer({ cert: readFileSync(config.tls.cert), key: readFileSync(config.tls.key) }, async (req, res) => {
  try {
    const tabla = /^\/__prueba\/tabla\/([a-z_]+)$/.exec(req.url);
    if (tabla && TABLAS.has(tabla[1])) {
      const filas = DB.sqlite.prepare(`SELECT * FROM ${tabla[1]}`).all().map((f) => ({ ...f, password_hash: undefined }));
      res.writeHead(200, { "content-type": "application/json" });
      res.end(JSON.stringify(filas));
      return;
    }
    const partes = [];
    for await (const p of req) partes.push(p);
    if (req.method === "POST" && req.url === "/__prueba/d1") {
      const { sql, params = [] } = JSON.parse(Buffer.concat(partes).toString("utf8"));
      const st = DB.sqlite.prepare(sql);
      const salida = /^\s*select\b/i.test(sql)
        ? { results: st.all(...params).map((f) => ({ ...f, password_hash: undefined })) }
        : { changes: Number(st.run(...params).changes) };
      res.writeHead(200, { "content-type": "application/json" });
      res.end(JSON.stringify(salida));
      return;
    }
    const headers = new Headers();
    for (const [k, v] of Object.entries(req.headers)) if (typeof v === "string") headers.set(k, v);
    const respuesta = await worker.fetch(new Request(`https://${req.headers.host}${req.url}`, {
      method: req.method, headers, body: partes.length && !["GET", "HEAD"].includes(req.method) ? Buffer.concat(partes) : undefined,
    }), env, ctx);
    const cuerpo = Buffer.from(await respuesta.arrayBuffer());
    res.writeHead(respuesta.status, Object.fromEntries(respuesta.headers));
    res.end(cuerpo);
  } catch (error) {
    res.writeHead(500, { "content-type": "text/plain" });
    res.end(String(error?.stack || error));
  }
});
servidor.listen(0, "127.0.0.1", () => console.log(`LISTO ${servidor.address().port}`));
