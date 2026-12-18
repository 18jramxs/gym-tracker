# Comprobaciones

Antes de subir nada:

```
python3 pruebas/comprobar.py
```

Si sale **Todo correcto**, se puede subir. Si sale algún **FALLA**, no.

La primera vez hace falta instalar el navegador de pruebas:

```
pip install playwright
playwright install chromium
```

## Por qué existe esto

El 18 de diciembre llegaron al móvil tres cosas rotas a la vez: la tarjeta
de dominadas sueltas no dejaba añadir nada, la leyenda del calendario decía
unos colores y las casillas otros, y la hora de "actualizado" se había
quedado parada días atrás. Las tres eran efectos colaterales de cambios
hechos en *otra* pantalla, y las tres las encontró Jose usando la app.

Estas comprobaciones abren la app en un navegador de verdad, pulsan botones
y miran que todo siga en su sitio. Las tres se habrían visto aquí.

## Qué mira (71 comprobaciones)

- **Arranque** — sin errores de JavaScript, y las cinco pantallas abren.
- **Rutina** — los seis días cargan, el volumen sigue en 164 series (sin
  contar el EMOM) y el reparto por día no ha cambiado.
- **Bloques** — los de la rutina se resuelven bien y no se ofrece ningún
  agonista en ningún día: ni dos del mismo grupo, ni sóleo con gemelo.
- **Emparejar** — marcar y desmarcar, el trío, que lo escrito no se pierda
  al reordenar, que persista al recargar, que no se arrastre a otro día y
  que el botón de volver a la rutina funcione.
- **Descansos** — los 180 / 150 / 120 de cada ejercicio suelto y los 45 en
  bloque, y que el EMOM no enseñe descanso.
- **Dominadas sueltas** — que abra, que el botón Añadir funcione de verdad
  y que los dos números no digan lo mismo.
- **Bloqueo de ejercicio** — el punto cierra y reabre los campos.
- **Interfaz** — la leyenda del calendario, que ningún texto se corte y que
  la página no se vaya de ancho.
- **Memoria** — que los listeners y los nodos se estabilicen con el uso (se
  fuerza el recolector antes de medir; si no, la basura pendiente parece
  una fuga).
- **Reinicio del 1 de enero** — se simula esa fecha y se comprueba que
  borra los datos, que antes guarda una copia con los entrenos dentro y que
  la app queda usable.

## Al añadir algo nuevo a la app

Añadir aquí su comprobación. Cuesta cinco minutos y es lo que evita que un
cambio en una pantalla rompa otra sin que nadie se entere.
