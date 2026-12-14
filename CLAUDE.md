# Automatización Tikariy

Radar de licitaciones (`backend/`, Python), panel del CEO (`frontend/`, Next.js) y base en Supabase (`backend/supabase/`). Guías en `docs/` y comandos en `COMO-CORRER.md`.

## Negocio de Tikariy

**Tikariy SAS vende juguetes y mobiliario educativo para niños de 2 a 7 años.** No es una empresa de impresos, papelería ni productos promocionales: un resumen de diciembre de 2026 lo describió así por error.

- **Clientes:** colegios, jardines infantiles, centros de estimulación temprana, instituciones de primera infancia y familias.
- **Líneas del sitio (tikariy.co):** Musicales, Miniarco, Ludotecas, Didácticos y Deportivos, con secciones para instituciones y para padres.
- **Productos destacados:** Cama Apilable Ciclo Inicial, gimnasio de espuma polimotor de 18 piezas (TKP146), circuito psicomotor de 92 piezas (TKP144) y el pack de desarrollo psicomotor (gimnasio y circuito).
- **Trayectoria:** 15 años, más de 500 instituciones equipadas y más de 4.500 familias. Sede en Bogotá, con envíos a todo Colombia.
- **Líneas complementarias:** material pedagógico, deportes, instrumentos musicales, menaje y libros de literatura infantil (UNSPSC 5510). La **papelería y los útiles escolares son una línea secundaria**.
- **No son del negocio:** imprenta, impresos publicitarios, litografía, material POP, pendones, vallas, souvenirs ni productos promocionales. El perfil los excluye (`exclusion_imprenta` en `backend/config/perfil.yaml`).

### Cómo vende al Estado
- **Sector:** educación y primera infancia. Entes rectores: MEN e ICBF.
- **Compradores en SECOP:** el ICBF y sus regionales, las 97 secretarías de educación certificadas, gobernaciones y alcaldías, e Integración Social de Bogotá, Buen Comienzo de Medellín y otros programas distritales.
- **Fuera de SECOP:** operadores del ICBF (EAS, compran con recursos de contratos de aporte), cajas de compensación (FONIÑEZ, derecho privado), Obras por Impuestos (dotación escolar por fiducia), OEI y Findeter. Ver `backend/config/fuentes_externas.yaml`.
- **El radar lee, además de SECOP I y II:** UNGM (portal de compras de la ONU, que cubre OIM, UNICEF, PNUD, FAO…) y OEI, en `backend/radar/externas.py`. Entran por el mismo filtro y salen en el boletín y el panel con su etiqueta de fuente. No publican presupuesto (`precio_base` = 0). Findeter tiene antibots: no se salta.
- **Colegios (fondos de servicios educativos):** compran por "Contratación régimen especial" pidiendo cotizaciones directo, y publican en SECOP II después de contratar (el contrato de Tikariy con la IE Santa Rita de Casia salió 3 meses después del pago). No son presentables: son prospectos. `backend/radar/colegios.py` los lee a diario (180 días) y el panel los muestra en Colegios. En 6 meses fueron unos 11.000 compras del tema de 4.400 colegios.
- **Tienda Virtual del Estado:** Acuerdo Marco de material pedagógico CCE-SNG-AMP-012-2026 (1.050 ítems; recibe proveedores nuevos durante toda su vigencia). El radar no lo cubre: los eventos llegan solo a proveedores inscritos.
- **Tikariy no tiene RUP.** Las modalidades que lo exigen (selección abreviada, subasta, licitación, concurso) quedan en prioridad baja. Topes: 100 M sin RUP y 70 M en las que lo exigen; mínimo 5 M.

## Forma de trabajo
- En español, con pasos numerados y una recomendación clara al final.
- El usuario decide: primero auditar e informar, cambiar después de su aprobación.
- Commits solo cuando los pide. El `git push` y el `npx supabase db push --remote --yes` (desde `backend/`) los corre él, y la migración va antes del código que la usa.
- Diseño: nada denso, sin emojis, montos resaltados, porcentajes en vez de conteos y vista previa antes de enviar.
- No tocar secretos ni la contraseña de la base.

## Comandos
- Todo lo de Python y la CLI de Supabase se corren dentro de `backend/`. Variables: `set -a; . ./.env; set +a`.
- Pruebas: `cd backend && python -m unittest discover -s tests`.
- Panel: `cd frontend && npm run verificar`.
