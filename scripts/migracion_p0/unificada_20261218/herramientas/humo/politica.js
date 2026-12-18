const p = require(process.argv[2] + '/src/network_policy.js');
const ok = (u) => (p.esEnlaceMapsExterno ? p.esEnlaceMapsExterno(u) : 'SIN_FUNCION');
console.log(JSON.stringify({ exporta: Object.keys(p).sort(), maps: ok('https://www.google.com/maps/@-33.4,-70.5,17z'),
  http: ok('http://www.google.com/maps/'), otro_host: ok('https://evil.com/maps/'), credenciales: ok('https://u:p@www.google.com/maps/'), puerto: ok('https://www.google.com:8443/maps/') }));
