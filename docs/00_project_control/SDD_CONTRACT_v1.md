# SDD Contract v1 — Frankenstein Fiscal
## Spec-Driven Development Contract (Kiro)

**Proyecto:** Frankenstein Fiscal — AI project-control platform for O&G capital projects
**Evento:** Kiroween 2026 · Categoría Frankenstein
**Owner y única desarrolladora:** Montserrat
**Motor SDD:** Kiro IDE (specs, steering, hooks)
**Repositorio:** `mbarbacardozo/frankenstein-fiscal` — PÚBLICO, licencia MIT (OSI)
**Creado:** 2026-11-27 · **Entrega interna:** 2026-12-03 · **Cierre oficial:** 2026-12-04 2:00 pm PT
**SDD Level:** Spec-Anchored (spec y código evolucionan juntos)

---

## 0. Principio

> Especificación primero. Diseño segundo. Código tercero. Validación siempre.
> El código es el detalle de implementación de la especificación, no al revés.

**Jerarquía de autoridad:**
1. `.kiro/steering/` — autoridad de contenido (producto, dominio O&G/EVM, tecnología, estructura).
2. Este contrato — autoridad de proceso.
3. `.kiro/specs/` — requisitos, diseño y tareas aprobados.
Ante conflicto, prevalece el steering.

---

## 1. Fases y puntos de control

| Fase | Artefacto en Kiro | Punto de control (aprueba Montserrat) |
|---|---|---|
| 1. Especificar | `requirements.md` | Revisado con criterio de fiscal: umbrales, casos borde, módulos |
| 2. Diseñar | `design.md` | Arquitectura, modelo de datos SQLite, flujo entre módulos |
| 3. Implementar | `tasks.md` ejecutado tarea por tarea | Cada tarea termina con tests en verde y un commit |
| 4. Validar | App desplegada + checklist §6 | Flujo completo sin errores en la URL pública |

No se salta ninguna fase. Si una tarea revela que el spec está mal, **se actualiza el spec primero** y después el código.

---

## 2. Contrato anti-alucinación

| ID | Regla |
|---|---|
| AH-01 | Nunca generar código para una función que no esté en el spec aprobado |
| AH-02 | Nunca asumir un requisito no escrito: ante ambigüedad, detenerse, señalar, proponer 2-3 opciones y esperar decisión |
| AH-03 | El LLM de la app nunca calcula números: solo redacta con métricas calculadas por Python con tests |
| AH-04 | El LLM nunca fija valores de avance ni de costo; la visión solo aporta evidencia |
| AH-05 | Solo datos sintéticos en el repo. Cero datos de empresas reales |
| AH-06 | Nunca hardcodear API keys: solo `.env` local o secrets de Streamlit Cloud |
| AH-07 | Nunca commitear `.env`, `data/app.db` ni rutas absolutas locales |
| AH-08 | Nunca asumir que una API o modelo funciona sin un smoke test real (Gate 0) |
| AH-09 | `.kiro/` siempre en la raíz y fuera de `.gitignore` |

---

## 3. Firewall de meta-gobernanza

Lección aprendida de proyectos anteriores: semanas de documentos sin código ejecutable.

- **Regla:** cada bloque de trabajo produce al menos un artefacto ejecutable (script, test, página, config).
- **Máximo 2 bloques seguidos** solo de documentación. Al tercero, parar y volver al código.
- **Este contrato y el steering son los únicos documentos de control.** No se crean más.
- **Prueba de fuego:** después del bloque, ¿hay archivos nuevos o modificados en `src/`, `app/`, `scripts/` o `tests/`? Si no, alerta.

---

## 4. Gate 0 — Smoke tests (antes de escribir los módulos)

| Gate | Qué se prueba | Evidencia |
|---|---|---|
| G0-a | La API del LLM responde con la key de `.env` | Log con una respuesta de texto |
| G0-b | La API de visión acepta una foto de `data/photos/` | Log con la descripción de la foto |
| G0-c | El modelo de embeddings carga y compara 2 frases en español | Score impreso |

---

## 5. Prioridad bajo presión de tiempo

1. Datos sintéticos + Carga (módulo 1)
2. Control EVM con tests (módulo 3)
3. Match semántico (módulo 2)
4. Diagnóstico LLM + dashboard Halloween
5. Despliegue en Streamlit Cloud
6. Parte de avance (módulo 5)
7. Inspección visual (módulo 4)
8. Reporte de obra (módulo 6)
9. Hooks adicionales y detalles de humor

Checkpoint 2026-11-30 noche: si 1-4 no funcionan de punta a punta, 6-9 esperan.

---

## 6. Checklist de entrega (12 puntos)

- [ ] 1. Datos sintéticos generados por script, 10 proyectos, ≥ 2 flatline y ≥ 3 zombie
- [ ] 2. Carga valida el esquema y muestra errores claros
- [ ] 3. Match semántico corre al subir y muestra score y bandas
- [ ] 4. EVM con tests pytest en verde
- [ ] 5. Diagnóstico cita solo números calculados
- [ ] 6. Módulos 4-6 funcionando o explícitamente fuera del demo
- [ ] 7. App desplegada con URL pública HTTPS
- [ ] 8. `.kiro/` con steering, specs y ≥ 2 hooks en el repo público
- [ ] 9. Licencia MIT visible en el repo
- [ ] 10. Sin API keys ni datos reales en el historial de Git
- [ ] 11. Video < 3 min en YouTube, app funcionando en los primeros 15 s, Kiro visible en pantalla
- [ ] 12. Página Devpost completa (prueba de 30 segundos, Kiro en Built with) y **Submit** presionado

---

## 7. Control de cambios

1. Identificar qué spec o steering cambia y por qué.
2. Actualizar el documento en Kiro.
3. Regenerar o ajustar tareas.
4. Propagar al código y volver a correr tests.
5. Anotar la decisión en `docs/kiro-journey.md`.

*Adaptado del modelo SDD Contract usado en el proyecto MCI506 (2026), basado en Piskala, D. (2026), Spec-Driven Development, arXiv:2602.00180.*
