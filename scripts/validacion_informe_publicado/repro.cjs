const path=require('path'),fs=require('fs');
const A=process.argv[2];
const {resolverRaizAtlas}=require(path.join(A,'src/atlas_data_dir.js'));
const {leerEstadoOperacion}=require(path.join(A,'src/estado_operacion.js'));
const raiz=resolverRaizAtlas({configurada:''});
const e=leerEstadoOperacion(raiz);
const v=e.ok?path.join(e.reporteVigente,'viajes.csv'):null;
console.log(JSON.stringify({raiz,codigo:e.codigo,mensaje:e.mensaje,reporteVigente:e.reporteVigente,viajesExiste:v?fs.existsSync(v):false}));
