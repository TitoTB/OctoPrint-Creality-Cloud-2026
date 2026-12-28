# Prueba local del puente y la impresora virtual

Cambios publicados en `1.0.10`, verificados previamente con la revisión local `1.0.9.post19.dev1`. La prueba no modifica el flujo de impresión de CC Tools ni el núcleo de OctoPrint.

## Cambios

- Al iniciar un trabajo nuevo, el puente publica un error limpio si el anterior era una cancelación o desconexión del trabajo. Al finalizar correctamente, no arrastra un STOP anterior. Otros errores de hardware se conservan.
- En Ajustes → Creality Cloud 2026 aparece «Tiempo real: seguir la duración estimada del laminador». Está desactivado por defecto y solo funciona con el puerto `VIRTUAL`.
- Al importar un G-code con tiempos del laminador se añaden órdenes internas de sincronización, consumidas por OctoPrint. No se envían al firmware. Los movimientos se ejecutan y la duración real del trabajo se acompasa a la estimación.
- Las esperas se interrumpen al pausar o cancelar. El tiempo de pausa se excluye del reloj activo. Las consultas y la recepción de temperaturas permanecen disponibles.
- Los eventos confirmados de pausa y reanudación sincronizan el estado publicado en Creality sin reenviar la orden a OctoPrint.
- Se toleran diferencias de redondeo de hasta un milisegundo entre marcas del laminador. El reloj resultante sigue siendo monótono; los retrocesos mayores se rechazan.

## Instalación de la prueba

1. Con OctoPrint sin un trabajo activo, instalar o actualizar el plugin y reiniciar OctoPrint.
2. Reconectar `VIRTUAL`, conservando el modelo Ender-3 V3 y el volumen configurados.
3. Activar la opción de tiempo real en los ajustes del puente y guardar.
4. Importar de nuevo el G-code o enviar un laminado nuevo por API. Los archivos que ya estaban guardados antes de activar la opción deben volver a importarse.
5. Comprobar la limpieza de `err` al inicio, el avance, la finalización y la valoración existente por API. La prueba elegida debe ser la bandeja corta, no la de una hora.

La duración objetivo depende de los tiempos que incluya cada archivo. Un archivo sin esos tiempos no puede sincronizarse con esa cronología. El modo virtual no acredita por sí mismo recompensas en servicios externos.

## Verificación local

Pruebas de Python 3.9:

```text
python -m unittest discover -s tests -v
```

Cubren el arrastre de errores, preservación de errores de hardware, marcas monotónicas, lectura del archivo en bloques, reimportación sin duplicados, duración activa, pausa, cancelación, cambio de trabajo y exclusión de impresoras físicas.

## Resultado de la prueba real en el simulador

La revisión local superó 26 pruebas y la importación completa del G-code antes del ensayo en OctoPrint 1.11.8 / Python 3.9.2, con una Ender-3 V3 en el puerto VIRTUAL.

- Duración del laminador: 1317,249 segundos.
- Tiempo activo medido entre los eventos de OctoPrint, descontando la pausa: 1317,298 segundos.
- Pausa medida: 77,340 segundos; duración total: 1394,638 segundos.
- Creality confirmó el cambio de pausa (5) a impresión (1), y al final mostró 100 %, estado finalizado (2) y printErr 0 en dos consultas separadas.
- La geometría de la bandeja se conservó y sus materiales se prepararon como una única bobina de PLA en el 3MF antes de laminar; el G-code resultante no contiene referencias T1. Esa preparación pertenece al experimento de FlowSlicer, no al procesamiento de herramientas del puente.

La prueba no publicó una valoración nueva ni verificó recompensas. La creación del historial de una impresión iniciada directamente desde OctoPrint sigue pendiente de investigación en [ROADMAP.md](ROADMAP.md).
