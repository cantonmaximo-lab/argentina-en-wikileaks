# Consigna de codificación de postura: comentario contra hechos (etapa 2)

- **Codificador:** Claude, modelo claude-opus-5-5, el 9/12/2026. La codificación se hizo dentro de la sesión de trabajo: el modelo leyó cada oración y aplicó estas definiciones. No hubo llamada a una API ni un prompt fijo; esta consigna es la regla que se aplicó.
- **Muestra:** 120 oraciones de cables de la embajada en Buenos Aires que hablan del gobierno nacional: 60 de secciones COMMENT y 60 del relato de hechos. Archivo: `e2_muestra_postura_codificada.csv` (columnas parte, oracion, postura).
- **A ciegas:** las oraciones se presentaron mezcladas y sin indicar si venían del comentario o de los hechos. La columna `parte` se unió después.
- **Limitación:** el script que sorteó las 120 oraciones no se guardó y no hay semilla registrada. La muestra está fija en el CSV, pero el sorteo no se puede reproducir.

## Variable `postura`: postura de la oración hacia el gobierno argentino (presidente, ministros, "GoA")
- **+** favorable: lo presenta como competente, exitoso, razonable, cooperativo o fortalecido.
- **-** desfavorable: lo presenta como errático, confrontativo, opaco o manipulador, debilitado, con políticas que fallan o con motivos puramente políticos.
- **0** neutra: relata hechos, anuncios, cifras o dichos sin evaluación.

Reglas:
- Se codifica lo que dice la oración, sin conocimiento externo.
- Si la oración cita a otro (un opositor, un empresario), se codifica la postura que transmite la oración tal como está escrita.
- Ante la duda entre 0 y +/-, se elige 0.

Resultado: oraciones desfavorables, 42% en el comentario contra 20% en los hechos (prueba exacta de Fisher, p = 0,017). No hubo segundo codificador humano para esta variable.
