# Insumos para la fase 2 del panel

Lo que hay que reunir para construir las plantillas de documentos, el cálculo de costos y margen, el agente IA y las campañas. El diseño completo está en la memoria del proyecto ("Fase 2 del panel").

> **Esta carpeta no se sube a GitHub.** Todo lo que pongas aquí queda solo en este computador (ver `.gitignore`). Lo único que se versiona es este archivo.
> Pon cada archivo en su subcarpeta y marca la casilla cuando esté.

## 1. Documentos que mandan hoy al SECOP → `1-documentos-secop/`

Sirven para hacer las plantillas LaTeX. Traer los de uno o dos procesos reales a los que ya se presentaron, **en Word si existe**, porque en PDF se pierde el formato exacto.

- [ ] Carta de presentación de la oferta
- [ ] Propuesta económica o formato de precios, con la tabla de ítems
- [ ] Certificado de pago de seguridad social y parafiscales
- [ ] Declaraciones o formatos juramentados (inhabilidades, multas, compromiso anticorrupción, etc.)
- [ ] Ficha técnica o anexo técnico que llenan con sus productos
- [ ] Cualquier otro formato que repitan en cada proceso

Anotar cuáles son **siempre iguales** y cuáles **cambian por proceso**:

| Documento | ¿Fijo o cambia? | Qué cambia |
|---|---|---|
| | | |

## 2. Documentos fijos de la empresa → `2-documentos-empresa/`

No se generan: se adjuntan tal cual al paquete.

- [x] RUT
- [x] Certificado de Cámara de Comercio (el más reciente; vence a los 30 días, se renueva por proceso)
- ~~RUP~~: Tikariy no tiene RUP
- [x] Cédula del representante legal
- [x] Certificación bancaria
- [ ] Certificaciones de experiencia o contratos anteriores ejecutados
- [ ] Estados financieros (los piden en selección abreviada y licitación)

## 3. Costos y producción → `3-costos/`

- [ ] **Archivo de costos por producto** (Excel o CSV). Columnas ideales:

  | Columna | Ejemplo |
  |---|---|
  | Producto o código | Silla infantil plástica / TKP146 |
  | Costo unitario (COP) | 45.000 |
  | ¿Incluye IVA? | Sí / No |
  | Proveedor | Taller propio / Proveedor X |
  | ¿Fabricado o comprado? | Fabricado |
  | Tiempo de producción o entrega (días) | 10 |

- [ ] Lista de precios de venta o una cotización reciente (opcional, para comparar)

## 4. Datos y decisiones (no hace falta archivo; se pueden escribir aquí)

- Razón social:
- NIT:
- Dirección:
- Teléfono:
- Correo:
- Representante legal (nombre y cédula):
- Margen mínimo para presentarse (%):
- Descuento máximo aceptable (%):
- Capacidad de producción aproximada por mes:
- Ciudades o zonas a las que no conviene entregar:

## 5. Para las campañas de correo

- Buzón de tikariy.co que se usará (por ejemplo, ventas@tikariy.co):
- [ ] Acceso al DNS en Hostinger. No es un archivo: se configura junto con Claude cuando se llegue a esa parte.

## 6. Para comparar el radar → `4-leadcitaciones/`

- [ ] Correos de Leadcitaciones de dos o tres semanas (exportados como .eml o PDF, o reenviados)

## 7. Bloqueante aparte

- Plan de hosting en Hostinger (hPanel → Hosting): define dónde se publica el panel y dónde vive el motor de documentos.
