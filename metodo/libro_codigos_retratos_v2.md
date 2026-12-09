# Libro de códigos de retratos, versión 2 (borrador)

Se codifica solo lo que dice la oración, sin conocimiento externo.

## ok
1 si la oración se refiere a la figura indicada. 0 si se trata de otra persona (homónimo) o si "Kirchner" es ambiguo entre Néstor y Cristina. Si es 0, no se codifica nada más.

## tono: cómo queda la figura ante un lector neutral
- **+**: competencia, éxito, popularidad, fuerza electoral o política, elogios.
- **-**: fracaso, debilidad, impopularidad, sospecha de corrupción o manipulación, críticas, rigidez.
- **0**: agenda, cargo, reuniones, posiciones de política sin juicio sobre la persona.
- **Regla A.** El alineamiento con EE.UU. no define el tono por sí solo; va en rasgos (A o H). Solo es "-" si la oración lo presenta como un defecto ("mistrust", "hostile").
- **Regla B.** Lo que la figura dice de sí misma es "+" solo si es un autoelogio explícito ("most important", "wholly successful").
- **Regla C.** Ante la duda entre 0 y +/-, se elige 0.

## rasgos: cero o más letras
C confrontativo · P pragmático o negociador · K competente · I incompetente · D poderoso o dominante · W débil · U popular · N impopular · A cercano a EE.UU. · H hostil a EE.UU. · O opaco o corrupto · R rígido.
Van letras, no nombres ni temas. Si no hay rasgo, queda vacío.

## voz: quién hace la caracterización
- **F**: la propia figura habla o actúa como fuente ("Massa said", "De Vido noted", "Redrado claimed").
- **T**: otra persona citada, que no es la embajada ni la figura (fuentes, medios, analistas, otros políticos).
- **E**: la embajada narra o evalúa sin atribuir a nadie.
- **Regla.** Si la oración cita a la figura, la voz es F, aunque la embajada la parafrasee.
