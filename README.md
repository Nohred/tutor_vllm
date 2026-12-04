# Tutor de estudio local con vLLM

![Interfaz del tutor: respuesta con cita a la página de los apuntes, quiz interactivo y ajustes del modelo](docs/captura.png)

Astro + React (:4321) -> FastAPI con agente propio (:8080) -> vLLM en Docker (:8000). Sin Streamlit, Ollama ni servicios externos.

## Encender
```bash
# Una vez
python3 -m venv ~/.venvs/tutor
~/.venvs/tutor/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
~/.venvs/tutor/bin/pip install fastapi uvicorn openai pypdf sentence-transformers python-multipart pytest
(cd frontend && npm install)

docker compose --profile main up -d     # espera a que :8000/health responda
python3 scripts/smoke_vllm.py
bash scripts/backend.sh                 # otra terminal
cd frontend && npm run dev              # otra terminal; abre http://127.0.0.1:4321
```
Pruebas: `cd backend && ~/.venvs/tutor/bin/python -m pytest`. Apagar: `docker compose --profile main down`.

## Cómo funciona
- **Modelo:** Qwen2.5-3B-Instruct-AWQ (licencia Qwen Research, no comercial), float16 porque Turing no tiene bfloat16.
- **Agente** (`backend/app/agent.py`): hasta 5 pasos; los errores de herramientas vuelven al modelo. Como el 3B suele anunciar herramientas sin llamarlas, el backend fuerza la primera cuando la intención es clara (`first_tool`); el resto lo decide el modelo. El turno termina al crear un quiz y se agregan las fuentes consultadas si faltan citas.
- **Herramientas:** `buscar_apuntes`, `crear_quiz` (JSON forzado por esquema), `ver_progreso`, `calcular`.
- **Contexto** (`context.py`): 8192 tokens; resume turnos viejos y recorta si hace falta. El conteo previo es estimado.
- **RAG:** PDF, trozos de 200 palabras, multilingual-e5-small en CPU, coseno con umbral 0.82 (calibrado con el PDF de ejemplo).
- Los datos viven en `~/tutor-data`, en ext4: el disco NTFS no permite ejecutar binarios.

## Finetuning
```bash
conda create -n tutor-ft python=3.12 && conda activate tutor-ft
pip install torch transformers trl peft bitsandbytes datasets openai
python finetune/build_dataset.py        # revisa antes finetune/ejemplos.txt
docker compose --profile main down
python finetune/train.py
docker compose --profile lora up -d
python finetune/evaluate.py
```
Resultado (30 preguntas de 4 temas reservados, salida exacta del formato): base 0/30, base con el formato pedido en el prompt 21/30, LoRA 30/30. QLoRA: 5.2 min, 1.28 GB de pico; pérdida de validación 1.531, 1.372 y 1.411 por época (sobreajuste leve en la tercera). El LoRA aprendió la forma, pero varias pistas son incorrectas: con 62 respuestas únicas y 1.5B no aprende contenidos. El detalle queda en `~/tutor-data/evaluacion.md`. En el perfil lora el chat va sin herramientas. Las respuestas de entrenamiento las redactó Claude y las aprobó la persona autora de la práctica.

Enseña estilo (pista, pregunta, siguiente paso), no conocimientos. Para verlo en la GUI elige `tutor-lora` y pon "Eres un tutor." como system prompt.

## Demo de 5 minutos
1. Sube `demo/apuntes.pdf`. 2. "¿Qué es backpropagation?": abre la tarjeta y muestra la cita. 3. Pide un quiz y contéstalo. 4. "¿En qué tema voy peor?" 5. Pregunta algo fuera de los apuntes. 6. Cambia el system prompt y la temperatura.

## Medido en RTX 2070 (8 GB), vLLM 0.34.0
103 tok/s en el smoke test, TTFT 0.08 s, 5.7 GB de VRAM. 22 turnos sin errores de contexto. Dos peticiones en paralelo: ~82 tok/s cada una.

## Limitaciones
Un modelo 3B puede saltarse una herramienta o redactar preguntas flojas. No hay OCR. La base LoRA (1.5B) y la principal (3B) no caben juntas en 8 GB.
