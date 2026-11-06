# Auto LoRA Prompt Plot

Custom node de ComfyUI que aplica varias LoRAs de forma independiente y genera
un prompt correspondiente a cada una, añadiendo sus palabras activadoras al
prompt base.

Incluye dos nodos:

- **LoRA Prompt Plot (Selected LoRAs: Add Triggers to Prompt)**: eliges las
  LoRAs una por una en filas dinámicas.
- **LoRA Prompt Plot (Folder: Add Triggers for Each LoRA)**: eliges una carpeta
  de `models/loras` y procesa todas las LoRAs que contiene directamente, sin
  recorrer sus subcarpetas.

## Instalación

1. Coloca la carpeta `autoLora` dentro de `ComfyUI/custom_nodes/`.
2. Reinicia ComfyUI y recarga la interfaz del navegador.

No hay dependencias adicionales a las que ya incluye ComfyUI.

## Uso

1. Añade **LoRA Prompt Plot (Selected LoRAs: Add Triggers to Prompt)** y conecta
   `MODEL` y `CLIP`.
2. Introduce el prompt base y las intensidades en `strengths`, separadas por
   comas, por ejemplo `0.7,1.0`.
3. Pulsa **➕ Add LoRA** para crear una fila por LoRA.
4. En cada fila:
   - El interruptor verde activa la LoRA; el gris la omite.
   - Pulsa el nombre para abrir el selector de LoRAs.
   - Pulsa **×** para eliminar la fila.
5. Conecta `models`, `clips` y `prompts` a los nodos siguientes. Envía
   `prompts` a **CLIP Text Encode**, y su conditioning junto con los modelos y
   CLIPs correspondientes al sampler.

Las filas se guardan en el workflow. No existe un límite fijo de filas. Cada
LoRA habilitada se aplica a cada intensidad configurada. Por ejemplo, tres
LoRAs y dos intensidades producen seis combinaciones.

Los archivos [`examples/api_prompt.json`](./examples/api_prompt.json) y
[`examples/api_prompt_folder.json`](./examples/api_prompt_folder.json) muestran
grafos mínimos en formato API para ambos nodos. Antes de ejecutarlos, sustituye
los nombres de checkpoint y LoRA, o la carpeta, por valores disponibles en tu
instalación.

### LoRA Prompt Plot (Folder: Add Triggers for Each LoRA)

Conecta `MODEL` y `CLIP`, escribe el prompt y las intensidades como en el nodo
anterior y selecciona una carpeta en `folder`. El valor `.` representa la raíz
de `models/loras`. Solo se procesan LoRAs directamente dentro de la carpeta
elegida; selecciona una subcarpeta por separado para procesar sus archivos.
Este nodo genera las mismas tres listas alineadas (`models`, `clips` y
`prompts`) y usa la misma extracción de activadores que el nodo de selección
manual.

## Palabras activadoras

Para cada LoRA se combinan, sin duplicados:

1. Todas las palabras de `trainedWords` y todas las etiquetas de
   `ss_tag_frequency` en los metadatos de archivos `.safetensors` y `.sft`.
2. Las palabras guardadas para esa LoRA en `loras_tags.json`, situado en el
   directorio base de ComfyUI.

Las etiquetas de `ss_tag_frequency` se ordenan por frecuencia y se combinan con
`trainedWords` sin duplicados. `ss_tag_frequency` contiene etiquetas de
subtítulos y no garantiza que cada etiqueta sea un activador intencional; al
añadirlas todas, el prompt puede quedar largo o incluir términos no deseados.
Si no se encuentran palabras activadoras, se añade al prompt el nombre del
archivo LoRA sin ruta ni extensión. El nodo no hace peticiones de red.

## Entradas y salidas

| Entrada/salida | Descripción |
| --- | --- |
| `model`, `clip` | Modelo y CLIP base; cada LoRA parte de estos valores. |
| `prompt` | Prompt base al que se añaden los activadores. |
| `strengths` | Una o más intensidades numéricas, separadas por comas. |
| Filas LoRA | Selección dinámica, con control de activación por fila. |
| `models`, `clips`, `prompts` | Listas alineadas: cada elemento corresponde a la misma combinación de LoRA e intensidad. |

Los identificadores internos son `LoraPromptPlot` y `LoraPromptPlotFolder`.

## Referencias

La estructura inicial del custom node sigue
[ComfyUI-CustomNodes-Template](https://github.com/jhj0517/ComfyUI-CustomNodes-Template).
La extracción y selección de activadores toma como referencia
[ComfyUI-Lora-Auto-Trigger-Words](https://github.com/idrirap/ComfyUI-Lora-Auto-Trigger-Words).
La generación de varias salidas por LoRA se inspira en
[ComfyUI-LoRAPlotNode](https://github.com/Hearmeman24/ComfyUI-LoRAPlotNode).
Las filas dinámicas compactas —interruptor, selector y eliminación por fila—
se inspiran en la interfaz de
[ComfyUI-H3-PowerLoraStack](https://github.com/cicalooo/ComfyUI-H3-PowerLoraStack).

## Licencia

El código de este proyecto se distribuye bajo Apache-2.0; consulta el archivo
[LICENSE](./LICENSE). GitHub no detecta una licencia para los repositorios de
la plantilla, Auto Trigger Words y LoRAPlotNode. El repositorio H3 Power Lora
Stack declara Apache-2.0. Las referencias anteriores describen la inspiración
del proyecto; no redistribuyas código de terceros sin comprobar sus licencias
y cumplir sus términos.
