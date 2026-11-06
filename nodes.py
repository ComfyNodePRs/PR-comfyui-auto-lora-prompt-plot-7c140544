import json
import os
import posixpath
import re

import comfy.sd
import comfy.utils
import folder_paths


class AnyType(str):
    """ComfyUI wildcard type used for dynamically named LoRA inputs."""

    def __ne__(self, other):
        """Allow dynamic LoRA row values through ComfyUI's type validation."""
        return False


ANY = AnyType("*")


class FlexibleOptionalInputType(dict):
    """Declare any ``lora_N`` key as a valid optional input to the node."""

    def __getitem__(self, key):
        """Return the wildcard socket type for a LoRA row name."""
        if re.fullmatch(r"lora_\d+", key):
            return (ANY,)
        raise KeyError(key)

    def __contains__(self, key):
        """Recognize numbered LoRA rows without limiting their count."""
        return bool(re.fullmatch(r"lora_\d+", key))


def _normalise_words(words):
    """Return non-empty trigger words as a trimmed list of strings."""
    if isinstance(words, str):
        try:
            decoded_words = json.loads(words)
        except json.JSONDecodeError:
            words = [words]
        else:
            words = decoded_words if isinstance(decoded_words, list) else [words]
    if not isinstance(words, list):
        return []
    return [word.strip() for word in words if isinstance(word, str) and word.strip()]


def _cached_trigger_words(lora_name):
    """Read trigger words for ``lora_name`` from ComfyUI's local JSON cache."""
    cache_path = os.path.join(folder_paths.base_path, "loras_tags.json")
    if not os.path.isfile(cache_path):
        return []

    with open(cache_path, encoding="utf-8") as cache_file:
        cache = json.load(cache_file)
    if not isinstance(cache, dict):
        raise ValueError(f"Invalid LoRA trigger cache: {cache_path}")
    return _normalise_words(cache.get(lora_name, []))


def _metadata_trigger_words(lora_path):
    """Extract training tags from a safetensors LoRA header, when available.

    Combine Civitai-compatible ``trainedWords`` with ``ss_tag_frequency`` tags,
    ordered by their combined frequency across datasets.
    """
    if os.path.splitext(lora_path)[1].lower() not in {".safetensors", ".sft"}:
        return []

    with open(lora_path, "rb") as lora_file:
        header_size_data = lora_file.read(8)
        if len(header_size_data) != 8:
            raise BufferError(f"Invalid safetensors header: {lora_path}")
        header_size = int.from_bytes(header_size_data, "little", signed=False)
        if header_size <= 0:
            raise BufferError(f"Invalid safetensors header size: {lora_path}")
        header = lora_file.read(header_size)
        if len(header) != header_size:
            raise BufferError(f"Incomplete safetensors header: {lora_path}")

    header_data = json.loads(header)
    if not isinstance(header_data, dict):
        raise ValueError(f"Invalid safetensors header: {lora_path}")
    metadata = header_data.get("__metadata__", {})
    if not isinstance(metadata, dict):
        return []

    words = _normalise_words(metadata.get("trainedWords", []))

    tag_frequency = metadata.get("ss_tag_frequency")
    if isinstance(tag_frequency, str):
        tag_frequency = json.loads(tag_frequency)
    if not isinstance(tag_frequency, dict):
        return words

    counts = {}
    for dataset in tag_frequency.values():
        if isinstance(dataset, dict):
            for tag, count in dataset.items():
                tag = str(tag).strip()
                if tag:
                    counts[tag] = counts.get(tag, 0) + count
    words.extend(sorted(counts, key=counts.get, reverse=True))
    return list(dict.fromkeys(words))


def _get_trigger_words(lora_name, lora_path):
    """Combine metadata and local-cache trigger words without duplicates."""
    words = _metadata_trigger_words(lora_path) + _cached_trigger_words(lora_name)
    return list(dict.fromkeys(words))


def _make_prompt(prompt, words):
    """Append comma-separated trigger words to the user's base prompt."""
    prompt = prompt.strip()
    trigger_text = ", ".join(words)
    if prompt and trigger_text:
        separator = " " if prompt.endswith(",") else ", "
        return f"{prompt}{separator}{trigger_text}"
    return prompt or trigger_text


def _lora_parent_folder(lora_name):
    """Return a LoRA's normalized folder, using ``.`` for the loras root."""
    return posixpath.dirname(lora_name.replace("\\", "/")) or "."


def _available_lora_folders(lora_names):
    """Return the LoRA root and folders that contain registered LoRA files."""
    folders = {"."}
    for lora_name in lora_names:
        parent = _lora_parent_folder(lora_name)
        while parent != ".":
            folders.add(parent)
            parent = posixpath.dirname(parent) or "."
    return [".", *sorted(folders - {"."}, key=str.lower)]


class LoraPromptPlot:
    """Apply selected LoRAs independently and emit matching prompts as lists.

    The frontend adds numbered ``lora_N`` rows dynamically. Each row may be
    either a legacy LoRA name or a mapping containing ``on`` and ``lora``.
    Every enabled LoRA is evaluated at every configured strength.
    """

    @classmethod
    def INPUT_TYPES(cls):
        """Declare fixed model/prompt inputs and flexible optional LoRA rows."""
        inputs = {
            "required": {
                "model": ("MODEL",),
                "clip": ("CLIP",),
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "strengths": ("STRING", {"default": "1.0"}),
            },
            "optional": FlexibleOptionalInputType(),
        }
        return inputs

    RETURN_TYPES = ("MODEL", "CLIP", "STRING")
    RETURN_NAMES = ("models", "clips", "prompts")
    OUTPUT_IS_LIST = (True, True, True)
    FUNCTION = "apply_loras"
    CATEGORY = "LoRA/Auto Prompt"

    def apply_loras(
        self,
        model,
        clip,
        prompt,
        strengths,
        **lora_inputs,
    ):
        """Return aligned model, CLIP, and prompt lists for each combination.

        ``lora_inputs`` is sorted by row number. Disabled/empty rows are skipped;
        each remaining LoRA is applied to the same base model and CLIP for every
        parsed strength. Trigger words fall back to the LoRA basename if none
        are present in its metadata or the local cache.
        """
        lora_rows = []
        for key, value in lora_inputs.items():
            match = re.fullmatch(r"lora_(\d+)", key)
            if match:
                row = value if isinstance(value, dict) else {"on": True, "lora": value}
                if row.get("on", True):
                    name = row.get("lora")
                    if name and name != "None":
                        if not isinstance(name, str):
                            raise ValueError(f"LoRA row {match.group(1)} must contain a LoRA name.")
                        lora_rows.append((int(match.group(1)), name))
        lora_names = [name for _, name in sorted(lora_rows, key=lambda item: item[0])]
        if not lora_names:
            raise ValueError("Select at least one enabled LoRA.")

        try:
            strength_values = [float(value.strip()) for value in strengths.split(",") if value.strip()]
        except ValueError as exc:
            raise ValueError("Strengths must be comma-separated numbers.") from exc
        if not strength_values:
            raise ValueError("Enter at least one LoRA strength.")

        available_loras = set(folder_paths.get_filename_list("loras"))
        models = []
        clips = []
        prompts = []

        for lora_name in lora_names:
            if lora_name not in available_loras:
                raise ValueError(f"LoRA is not available in the loras folder: {lora_name}")
            lora_path = folder_paths.get_full_path("loras", lora_name)
            if lora_path is None:
                raise FileNotFoundError(f"LoRA file not found: {lora_name}")

            trigger_words = _get_trigger_words(lora_name, lora_path)
            if not trigger_words:
                trigger_words = [os.path.splitext(os.path.basename(lora_name))[0]]
            output_prompt = _make_prompt(prompt, trigger_words)

            lora = comfy.utils.load_torch_file(lora_path, safe_load=True)
            for strength in strength_values:
                model_lora, clip_lora = comfy.sd.load_lora_for_models(
                    model, clip, lora, strength, strength
                )
                models.append(model_lora)
                clips.append(clip_lora)
                prompts.append(output_prompt)
            del lora

        return (models, clips, prompts)


class LoraPromptPlotFolder:
    """Run the LoRA Prompt Plot workflow for every LoRA in one folder.

    Only files directly inside the selected folder are processed. Subfolders
    are available as separate folder selections and are not traversed.
    """

    @classmethod
    def INPUT_TYPES(cls):
        """Declare the shared prompt inputs and available LoRA folders."""
        lora_names = folder_paths.get_filename_list("loras")
        return {
            "required": {
                "model": ("MODEL",),
                "clip": ("CLIP",),
                "prompt": ("STRING", {"multiline": True, "default": ""}),
                "strengths": ("STRING", {"default": "1.0"}),
                "folder": (_available_lora_folders(lora_names), {"default": "."}),
            }
        }

    RETURN_TYPES = ("MODEL", "CLIP", "STRING")
    RETURN_NAMES = ("models", "clips", "prompts")
    OUTPUT_IS_LIST = (True, True, True)
    FUNCTION = "apply_folder"
    CATEGORY = "LoRA/Auto Prompt"

    def apply_folder(self, model, clip, prompt, strengths, folder):
        """Apply each direct child LoRA through the existing plot implementation."""
        lora_names = folder_paths.get_filename_list("loras")
        if folder not in _available_lora_folders(lora_names):
            raise ValueError(f"Folder is not available in the loras directory: {folder}")

        selected_loras = [
            lora_name
            for lora_name in lora_names
            if _lora_parent_folder(lora_name) == folder
        ]
        if not selected_loras:
            raise ValueError(f"No LoRAs found directly inside folder: {folder}")

        dynamic_inputs = {
            f"lora_{index}": {"on": True, "lora": lora_name}
            for index, lora_name in enumerate(selected_loras, start=1)
        }
        return LoraPromptPlot().apply_loras(
            model, clip, prompt, strengths, **dynamic_inputs
        )


# ComfyUI internal node identifiers and their Python implementations.
NODE_CLASS_MAPPINGS = {
    "LoraPromptPlot": LoraPromptPlot,
    "LoraPromptPlotFolder": LoraPromptPlotFolder,
}

# Human-readable labels shown in ComfyUI's node menu.
NODE_DISPLAY_NAME_MAPPINGS = {
    "LoraPromptPlot": "LoRA Prompt Plot (Selected LoRAs one by one: Add Triggers to Prompt for each selected lora)",
    "LoraPromptPlotFolder": "LoRA Prompt Plot (Folder: Add Triggers for Each LoRA found in that folder)",
}
