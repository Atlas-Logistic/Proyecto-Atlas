# OFICINA JAVO · actualización integral del 16 de diciembre de 2026

La base y pareja de retorno es Motor 5e5bef1 con Desktop bc804ce (2A74D1FB). El destino es 2dfb400 con Desktop 95d47b7 (A9A0342E). Ambos usan el puente 36B58BD4.

## Distribución privada

- [Destino](https://drive.google.com/file/d/1FnYpYd8_7r_dxXuHPhxIKdnftMvYPBZ_/view) y [manifiesto](https://drive.google.com/file/d/1ZCsimE9FARde6XmVsXx6JkzL0RN_FIO2/view). SHA-256 del manifiesto 03578f4849fe9008d3281317a3d0f3b02aac90c43e1d3cdc6bb3fba6cffa4dfe.
- Retorno en Mi unidad/Atlas_plataforma/distribucion/desktop/2026-12-10/desktop-bc804ce-2a74d1fb.zip con SHA-256 3634bf48d56968b503db5684704071aa8f3afb5ed21dd8260b89359afb56829f.
- Recuperar la rama kit/oficina-p0-integral-20261215 completa. Incluye el auxiliar y manifiesto histórico de oficina_acumulada. Usar la carpeta oficina_integral_20261216 para esta intervención.

## Procedimiento técnico desde esta carpeta

El ensayo validar.ps1 requiere una carpeta nueva bajo C:\Atlas\pruebas para -Base, el repositorio con ambas revisiones para -Repo y los mismos parámetros de paquetes. Se ejecuta antes de instalar, con copia de la base, tareas sintéticas y sin Cloud. Mantener Desktop cerrado. El instalador real comprueba equipo, ramas, cambios, huellas, identidad MBT, pendientes, PULL, custodia y excepción única 9145 permanente. Verifica el Motor antes de sustituir Desktop.

```powershell
$z='C:\Atlas\distribucion-20261215\desktop-95d47b7-a9a0342e.zip'
$r='C:\Atlas\distribucion-20261210\desktop-bc804ce-2a74d1fb.zip'
.\actualizar.ps1 -Paquete $z -PaqueteRecuperacion $r
.\actualizar.ps1 -Paquete $z -PaqueteRecuperacion $r -Aplicar -Confirmo ACTUALIZAR-OFICINA-INTEGRAL
```

## Retorno

```powershell
.\actualizar.ps1 -Operacion Revertir
.\actualizar.ps1 -Operacion Revertir -Aplicar -Confirmo RECUPERAR-OFICINA-INTEGRAL
```

Si falla el retorno, mantener Desktop cerrado y PULL pausado. Tras corregir la causa, repetir el último comando con -Operacion Recuperar. Conservar %LOCALAPPDATA%\Atlas\actualizacion_oficina_integral_20261216.json, su carpeta de respaldo y la rama de retorno.

## Almacenamiento

Base 0b33c67 con rutas de JAVO en contexto OFICINA, repositorios bajo Desktop\MBT\Proyecto y reservas en Proyecto-Atlas-lector-mvp-oficina\COORDINACION.md. Temporales limitados a patrones de Atlas, empresa-desktop, pip y pytest en TEMP del usuario. Sin disco externo, toda acción que exige archivo queda en espera. El mantenimiento periódico se limita a las clases automáticas del plan, hasta 500 por ciclo. La retención de reportes corresponde al Motor bajo turno. Para retirar la tarea independiente se usa scripts\almacenamiento\programar.ps1 -Equipo OFICINA -Quitar y mantenimiento_almacenamiento.py habilitar --equipo OFICINA --modo simulacion --por operador.
