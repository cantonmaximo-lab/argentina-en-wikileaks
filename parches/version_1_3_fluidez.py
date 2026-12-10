# Parche fluidez: el menu de arriba ya no frena el desplazamiento con la flecha.
# Antes, al entrar en una seccion, se llamaba scrollIntoView sobre el link del menu,
# lo que cortaba el desplazamiento suave de la pagina y la hacia volver atras.
# Ahora solo se mueve horizontalmente la barra del menu, y solo si cambia la seccion.
import sys, pathlib
p = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "index.html")
s = p.read_text(encoding="utf-8")
OLD = "if(e.isIntersecting){links.forEach(l=>l.setAttribute('aria-current',String(l.dataset.s===e.target.id)));const a=links.find(l=>l.dataset.s===e.target.id);a&&a.scrollIntoView({block:'nearest',inline:'nearest'})}"
NEW = "if(e.isIntersecting){const a=links.find(l=>l.dataset.s===e.target.id);if(!a||a.getAttribute('aria-current')==='true')return;links.forEach(l=>l.setAttribute('aria-current',String(l===a)));const n=a.closest('.navin'),ar=a.getBoundingClientRect(),nr=n.getBoundingClientRect();if(ar.left<nr.left||ar.right>nr.right)n.scrollLeft+=ar.left-nr.left-(nr.width-ar.width)/2}"
if NEW in s:
    print("Ya aplicado."); sys.exit(0)
n = s.count(OLD)
assert n == 1, f"Se esperaba 1 coincidencia, hay {n}"
p.write_text(s.replace(OLD, NEW), encoding="utf-8", newline="")
print("OK: parche de fluidez aplicado en", p)
