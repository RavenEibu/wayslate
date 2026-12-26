# Cómo se elige y publica una versión de Wayslate

La versión del programa tiene tres números, escritos como `MAYOR.MENOR.PARCHE`. Elegí el cambio de mayor alcance incluido desde la última publicación. La cantidad de commits y el tamaño del diff no determinan la versión.

| Tipo | Cuándo corresponde | Ejemplo |
| --- | --- | --- |
| MENOR | Hay una función visible o se amplía la CLI o el contrato de archivos de forma compatible. El tercer número vuelve a cero. | La 0.21.0 incorporó el perfil Lite y la ayuda por temas. Permitió usar proyectos existentes sin convertirlos a un formato nuevo. |
| PARCHE | Se corrige un error o se mejoran documentación, pruebas o implementación sin agregar funciones ni cambiar contratos. | Corregir un enlace o hacer que un comando vuelva a respetar una opción documentada llevaría de 0.21.0 a 0.21.1. |
| MAYOR | Se declara la estabilidad de 1.0.0 o se introduce una incompatibilidad que exige migrar. Se publica la guía de migración antes de cambiar el formato. | Reemplazar una clave obligatoria y dejar de leer la anterior exige explicar cómo convertir el archivo y cómo volver atrás. |

Una función es **visible** si alguien puede pedir una operación nueva, elegir una opción nueva o usar un campo nuevo con efecto documentado. Agregar un campo opcional conservando los valores predeterminados es compatible. Un cambio es **incompatible** si una invocación válida deja de funcionar, una respuesta rompe un consumidor admitido o un archivo válido requiere conversión para conservar su significado.

La versión del formato se declara en cada contrato. Solo se cambia cuando evoluciona ese formato. Actualizar el programa no implica reescribir el número de esquema de los proyectos.

## Avisos y continuidad

Antes de quitar un comando, opción o formato, anunciá su retiro y documentá el reemplazo. Mantené soporte durante una versión menor completa. Si se anuncia en 0.22.0, se conserva durante toda la serie 0.22.x. Si el retiro rompe compatibilidad, también exige una mayor y una guía de migración.

Cada publicación tiene un único tag `vX.Y.Z` en un commit de `main` con CI verde. No muevas ni recicles tags. Explicá cualquier salto en el historial. Las entradas 0.14.1, 0.15.0, 0.16.0, 0.20.0 y 0.22.0 del [historial](../CHANGELOG.md) son versiones no publicadas. No se crean tags retroactivos. Se omitió 0.19.0 y se documentó ese salto en la entrada de 0.20.0. La primera publicación posterior a 0.18.0 fue 0.21.0.

## Preparación reversible

1. Revisá lo que entró en `main`. Agregá al comienzo del historial una sección `## X.Y.Z`, una línea `Tipo: MENOR`, `Tipo: PARCHE` o `Tipo: MAYOR` y notas de cambios y migración. La auditoría verifica el incremento respecto de la entrada anterior. Una persona revisa que el tipo describa lo entregado.
2. Actualizá `pyproject.toml`, `tools/wayslate/_version.py`, README, START_WITH_AI, el índice de habilidades y el sitio. Regenerá el sitio con `python3 tools/site/build.py`.
3. Ejecutá las pruebas y comprobá los datos de versión sin red desde el portable con `python3 -I wayslate.pyz rollout --audit-release .`. El directorio debe contener las fuentes que se quieren revisar.
4. En un entorno de compilación, ejecutá `python3 tools/dev/release_audit.py --strict-dist --require-jsonschema`. Construí wheel, sdist y portable. Comprobá el wheel y el sdist con `python3 -m twine check dist/*.whl dist/*.tar.gz`. Probá el portable con Python aislado.
5. Integrá el PR, repetí las verificaciones sobre el SHA final de `main`, confirmá que la CI esté verde y que la versión no exista ya. Presentá el SHA completo, el tag, las notas y los archivos al dueño.

## Publicación con autorización explícita

El dueño debe aprobar expresamente el tag, la GitHub Release y la publicación en PyPI para esa versión y ese SHA. Puede aprobar las tres acciones juntas. Detenete si cambia el commit o si falta el permiso correspondiente.

1. Creá el tag sobre el SHA aprobado y verificá su destino remoto.
2. Publicá la GitHub Release para ese tag y adjuntá el portable verificado.
3. Ejecutá el flujo manual de PyPI desde el tag, confirmando su nombre exacto. Subí únicamente el wheel y el sdist. Una versión ya subida a PyPI no se puede reutilizar.
4. Verificá la publicación y el contenido descargado. Recién entonces actualizá el [registro de adopciones](rollout.md) y los consumidores. Una rama, una versión declarada o un borrador de release no bastan para autorizar una actualización.
