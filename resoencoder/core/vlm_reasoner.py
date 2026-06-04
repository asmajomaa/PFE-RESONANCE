"""
Lightweight Vision-Language Model Reasoner using Qwen2.5-VL-3B-Instruct.

Optimised for running under 8 GB VRAM via configurable quantisation and visual‑token
clamping (min_pixels / max_pixels). Falls back to a heuristic text caption
when the model or its dependencies are missing.

Usage:
    vlm = QwenVLReasoner()               # loads model lazily
    summary = vlm.caption("fig.png")      # plain‑text pedagogical description
    structured = vlm.caption_structured()  # full JSON dict
    vlm.close()                           # free GPU memory
"""

import gc
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, Optional, Union

import torch

logger = logging.getLogger("vlm_reasoner")

# ─────────────────────────────────────────────────────────────────────────────
# Structured prompts that guide the VLM to produce pedagogical JSON output
# ─────────────────────────────────────────────────────────────────────────────
_SYSTEM_PROMPT = (
    "You are an expert educational content auditor.  "
    "Analyse the uploaded image or diagram and respond with a JSON object "
    "containing exactly three keys:\n"
    '  "summary": a 2-3 sentence description highlighting pedagogical structure,\n'
    '  "concepts": a list of the key technical concepts depicted,\n'
    '  "relationship_type": one of "illustrates", "explains", "derived_from".\n'
    "Respond ONLY with valid JSON."
)

_USER_PROMPT = (
    "Describe this diagram/figure in detail, including any labels, equations, "
    "axes, arrows, or structural relationships shown."
)


class QwenVLReasoner:
    """
    Lightweight Vision-Language Model Reasoner using Qwen2.5-VL.

    Loads the model lazily on first use.  Quantisation can be controlled via
    the ``quantization`` parameter: ``"4bit"`` (default), ``"8bit"``, or
    ``None`` for full precision.  When the model or its Python dependencies
    are missing the class still works — ``caption()`` returns a short
    heuristic placeholder so the ingestion pipeline never crashes.
    """

    def __init__(
        self,
        model_name: str = "Qwen/Qwen2.5-VL-3B-Instruct",
        device: Optional[str] = None,
        quantization: Optional[str] = "4bit",  # "4bit", "8bit", or None
        min_pixels: int = 100352,   # ~128 × 28 × 28
        max_pixels: int = 200704,   # ~256 × 28 × 28
        max_new_tokens: int = 256,
    ):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model = None
        self.processor = None
        self._initialized = False

        self.model_name = os.getenv("RESONANCE_VLM_MODEL", model_name)
        self.quantization = quantization if self.device == "cuda" else None
        self.min_pixels = min_pixels
        self.max_pixels = max_pixels
        self.max_new_tokens = max_new_tokens

        # If MODAL_VLM_URL is set, route all captioning to the Modal serverless endpoint
        # instead of loading the model locally. Required for Render free tier (512 MB RAM).
        self._modal_url: Optional[str] = os.getenv("MODAL_VLM_URL")

        # We do *not* load the model here — it will be loaded on first call to
        # ``_ensure_model()`` to avoid unnecessary VRAM consumption when the
        # reasoner is never used.

    # ─────────────────────────────────────────────────────────────────────────
    # Model loading (lazy)
    # ─────────────────────────────────────────────────────────────────────────
    def _ensure_model(self) -> None:
        """Lazily load the model and processor if not already loaded."""
        if self._initialized:
            return

        try:
            self._load_model()
        except Exception as e:
            logger.warning(
                "Could not initialise VLM Reasoner: %s. "
                "Visual blocks will use fallback captions.", e
            )
            self.model = None
            self.processor = None
            self._initialized = False

    def _load_model(self) -> None:
        """Import transformers classes and load the model + processor."""
        # Qwen2.5-VL uses a dedicated class added in transformers ≥ 4.45
        try:
            from transformers import Qwen2_5_VLForConditionalGeneration as ModelCls
        except ImportError:
            # Older transformers — try the Qwen2-VL class (architecture compatible)
            try:
                from transformers import Qwen2VLForConditionalGeneration as ModelCls
            except ImportError:
                raise ImportError(
                    "transformers >= 4.37 with Qwen2-VL support is required.  "
                    "Run: pip install -U transformers"
                )

        from transformers import AutoProcessor

        logger.info(
            "Loading VLM: %s on %s (quantization=%s)",
            self.model_name, self.device, self.quantization,
        )

        load_kwargs: Dict[str, Any] = {
            "torch_dtype": torch.bfloat16 if self.device == "cuda" else torch.float32,
            "device_map": "auto" if self.device == "cuda" else None,
        }

        if self.quantization == "4bit":
            try:
                from transformers import BitsAndBytesConfig
                load_kwargs["quantization_config"] = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_compute_dtype=torch.bfloat16,
                    bnb_4bit_use_double_quant=True,
                    bnb_4bit_quant_type="nf4",
                )
            except ImportError:
                logger.warning("bitsandbytes not installed — falling back to full precision.")
        elif self.quantization == "8bit":
            try:
                load_kwargs["quantization_config"] = {"load_in_8bit": True}
            except Exception:
                logger.warning("8-bit quantisation not available — falling back to full precision.")

        self.processor = AutoProcessor.from_pretrained(
            self.model_name,
            min_pixels=self.min_pixels,
            max_pixels=self.max_pixels,
        )
        self.model = ModelCls.from_pretrained(self.model_name, **load_kwargs)
        self.model.eval()
        self._initialized = True
        logger.info("VLM Reasoner loaded successfully.")

    # ─────────────────────────────────────────────────────────────────────────
    # Public API
    # ─────────────────────────────────────────────────────────────────────────
    def _caption_via_modal(self, image_path: Union[str, Path]) -> Optional[str]:
        """POST image as base64 to Modal serverless VLM endpoint."""
        import base64
        import urllib.request
        import json as _json

        try:
            with open(image_path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()
            payload = _json.dumps({"image_b64": b64}).encode()
            req = urllib.request.Request(
                self._modal_url,  # type: ignore[arg-type]
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = _json.loads(resp.read())
            return data.get("caption") or data.get("summary")
        except Exception as e:
            logger.warning("Modal VLM call failed (%s) — using local fallback.", e)
            return None

    def caption(self, image_path: Union[str, Path]) -> str:
        """
        Generate a plain‑text pedagogical description of a diagram / figure.
        Routes to Modal serverless endpoint when MODAL_VLM_URL is set,
        otherwise runs the model locally (requires GPU/CUDA).
        """
        if self._modal_url:
            result = self._caption_via_modal(image_path)
            if result:
                return result
        raw = self._generate_raw_output(image_path)
        if raw is None:
            return self._fallback_caption(image_path)
        return self._extract_summary(raw)

    def caption_structured(self, image_path: Union[str, Path]) -> Dict[str, Any]:
        """
        Returns the full structured output as a dict with keys
        ``summary``, ``concepts``, and ``relationship_type``.
        """
        raw = self._generate_raw_output(image_path)
        if raw is None:
            return self._fallback_structured(image_path)
        # Try to parse the entire JSON response from the model
        parsed = self._parse_json_output(raw)
        if parsed and "summary" in parsed:
            return parsed
        # Fallback: wrap the raw text as the summary
        return {"summary": raw, "concepts": [], "relationship_type": "illustrates"}

    def close(self) -> None:
        """Release GPU memory by deleting the model and processor."""
        self.model = None
        self.processor = None
        self._initialized = False
        if self.device == "cuda":
            torch.cuda.empty_cache()
        gc.collect()
        logger.info("VLM Reasoner closed and GPU memory freed.")

    # ─────────────────────────────────────────────────────────────────────────
    # Core generation logic
    # ─────────────────────────────────────────────────────────────────────────
    def _generate_raw_output(self, image_path: Union[str, Path]) -> Optional[str]:
        """
        Run the VLM and return the raw decoded text.
        Returns ``None`` if the model is not initialised.
        """
        if not self._initialized:
            self._ensure_model()
        if not self._initialized:
            return None  # model loading failed

        try:
            from PIL import Image

            img_path = Path(image_path)
            if not img_path.exists():
                logger.warning("Image file not found: %s", image_path)
                return None

            pil_image = Image.open(img_path).convert("RGB")

            # Build structured messages in the Qwen2.5-VL chat format
            messages = [
                {"role": "system", "content": [{"type": "text", "text": _SYSTEM_PROMPT}]},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "image": pil_image,  # pass PIL image directly; cleaner than file://
                            "min_pixels": self.min_pixels,
                            "max_pixels": self.max_pixels,
                        },
                        {"type": "text", "text": _USER_PROMPT},
                    ],
                },
            ]

            # Tokenise using the chat template
            text_prompt = self.processor.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )

            # Use qwen_vl_utils if available, otherwise fall back to manual PIL processing
            try:
                from qwen_vl_utils import process_vision_info
                image_inputs, video_inputs = process_vision_info(messages)
            except ImportError:
                image_inputs = [pil_image]
                video_inputs = None

            proc_kwargs: Dict[str, Any] = {
                "text": [text_prompt],
                "images": image_inputs,
                "padding": True,
                "return_tensors": "pt",
            }
            if video_inputs:
                proc_kwargs["videos"] = video_inputs

            inputs = self.processor(**proc_kwargs)
            inputs = inputs.to(self.model.device)

            with torch.inference_mode():
                generated_ids = self.model.generate(
                    **inputs,
                    max_new_tokens=self.max_new_tokens,
                    do_sample=False,
                )

            # Trim input tokens to keep only the generated part
            trimmed_ids = [
                out[len(inp):]
                for inp, out in zip(inputs.input_ids, generated_ids)
            ]
            raw_text = self.processor.batch_decode(
                trimmed_ids,
                skip_special_tokens=True,
                clean_up_tokenization_spaces=False,
            )[0].strip()

            # Free CUDA cache after each inference
            if self.device == "cuda":
                del inputs, generated_ids, trimmed_ids
                torch.cuda.empty_cache()
                gc.collect()

            return raw_text

        except Exception as e:
            logger.error("VLM inference failed: %s", e)
            return None

    # ─────────────────────────────────────────────────────────────────────────
    # Output parsers & fallbacks
    # ─────────────────────────────────────────────────────────────────────────
    @staticmethod
    def _extract_summary(raw_text: str) -> str:
        """Extract the ``summary`` field from a JSON response or return raw text."""
        parsed = QwenVLReasoner._parse_json_output(raw_text)
        if parsed and "summary" in parsed:
            return parsed["summary"]
        return raw_text

    @staticmethod
    def _parse_json_output(text: str) -> Optional[Dict[str, Any]]:
        """
        Robust JSON parser: tries direct parsing, then regex extraction
        of the first JSON object, then finally None.
        """
        # Direct parse
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass

        # Try to extract JSON object via regex (handles multi‑line)
        # Find the outermost curly braces
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group())
                if isinstance(data, dict):
                    return data
            except json.JSONDecodeError:
                pass
        return None

    @staticmethod
    def _fallback_caption(image_path: Union[str, Path]) -> str:
        """Heuristic placeholder when VLM is unavailable."""
        img_path = Path(image_path)
        try:
            from PIL import Image
            if img_path.exists():
                with Image.open(img_path) as img:
                    w, h = img.size
                return (
                    f"[Figure ({w}×{h}) — {img_path.name}]: "
                    "diagram extracted from document page.  "
                    "Content likely illustrates concepts discussed in the surrounding text."
                )
        except Exception:
            pass
        return f"[Visual block — {img_path.name}]: diagram matching the proximate text."

    @staticmethod
    def _fallback_structured(image_path: Union[str, Path]) -> Dict[str, Any]:
        """Structured fallback when VLM is unavailable."""
        return {
            "summary": QwenVLReasoner._fallback_caption(image_path),
            "concepts": [],
            "relationship_type": "illustrates",
        }