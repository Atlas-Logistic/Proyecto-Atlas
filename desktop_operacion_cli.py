"""Canal manual de Desktop. No inicia ni consume PULL.

P-028 (493929): lo que este proceso escribe en stderr es lo que Desktop
muestra en la tarjeta. Antes, los avisos técnicos del Motor (por ejemplo
«Estado confirmado: 1 diario(s) de recuperación abiertos en Cloud:
['.atlas_custodia/diarios/…json']») salían por el manejador de último recurso
de logging y se mezclaban con el motivo real del rechazo. Ahora el registro
técnico se guarda aparte (logs/desktop_operacion.log, al terminar, fuera de
la sesión de escritura) y stderr lleva sólo el progreso y el mensaje para la
persona."""
import json
import logging
import logging.handlers
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))


class _Registro(logging.handlers.BufferingHandler):
    """Retiene los registros técnicos en memoria; nunca los imprime."""

    def __init__(self):
        super().__init__(capacity=10_000)
        self.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))

    def shouldFlush(self, record):
        return False

    def volcar(self):
        try:
            base = os.environ.get('ATLAS_DIAGNOSTICO_DIR')
            local = os.environ.get('LOCALAPPDATA')
            carpeta = (Path(base) if base else (Path(local) if local else Path.home()/'AppData'/'Local')/'Atlas'/'logs')
            carpeta.mkdir(parents=True, exist_ok=True)
            with (carpeta/'desktop_operacion.log').open('a', encoding='utf-8') as f:
                for registro in self.buffer:
                    f.write(self.format(registro)+'\n')
        except Exception:
            pass
        finally:
            self.buffer = []


def main():
    registro = _Registro()
    raiz = logging.getLogger()
    raiz.addHandler(registro)
    try:
        from atlas_core.desktop_operacion import ejecutar
        print(json.dumps(ejecutar(json.load(sys.stdin)),ensure_ascii=True))
    except Exception as e:
        logging.getLogger('desktop_operacion_cli').exception('operación Desktop rechazada')
        print(str(e),file=sys.stderr)
        sys.exit(1)
    finally:
        raiz.removeHandler(registro)
        registro.volcar()


if __name__ == '__main__':
    main()
