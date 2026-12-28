# Investigación pendiente

## Impresiones iniciadas en OctoPrint → Creality Cloud

Estado: pendiente de investigación. Anotado el 28 de diciembre de 2026; no incluido como nueva funcionalidad en 1.0.10.

Objetivo: que una impresión iniciada directamente desde OctoPrint aparezca correctamente en el Banco de trabajo y en el historial de Creality Cloud, sin enviar una segunda impresión.

El puente ya recibe los eventos locales y comunica estado, progreso y tiempos mediante IoT. Para un trabajo local asigna un identificador `local_<timestamp>` y marca `mcu_is_print`. El nombre del archivo solo se asigna explícitamente en la rama de impresión procedente de la nube.

Pasos pendientes:

1. Iniciar una prueba local corta y observar por API el dispositivo y el historial antes, durante y después para comprobar cómo trata Creality el identificador local.
2. Sincronizar el nombre del archivo y el ciclo de vida completo: inicio, pausa, reanudación, cancelación y finalización.
3. Si la nube no crea el registro automáticamente, identificar y validar el mecanismo de registro de una impresión ya iniciada. Las llamadas que ordenan imprimir no sirven como sustituto de ese registro.
4. Determinar qué identidad y credenciales necesita ese mecanismo y si puede utilizar las credenciales de dispositivo que ya gestiona el puente.
5. Evitar registros duplicados y recuperar la asociación tras una reconexión. Conservar los identificadores reales de los trabajos procedentes de Creality.

Criterio de aceptación: un único trabajo local visible y correctamente finalizado en la nube, sin duplicar la ejecución. Las recompensas deberán verificarse por separado; no se presuponen por registrar el trabajo.
