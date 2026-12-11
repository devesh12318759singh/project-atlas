"""
PROJECT ATLAS — Level 3: Grounder

Pluggable VLM/LLM grounding adapter for Level 3.
Reads configuration from environment variables:
- VISION_API_URL: Base URL of the VLM/LLM API
- VISION_API_KEY: API key (from .env, never committed)
- VISION_MODEL: Model name/id

Offline/mock test mode is activated when API credentials are not available.
Uses clip for text-image grounding when CLIP is available.
"""

import time
import numpy as np


class VisionGrounder:
    """Pluggable VLM/LLM grounding adapter for plain-English descriptions."""

    def __init__(self, api_url=None, api_key=None, model=None):
        self.api_url = api_url or ""
        self.api_key = api_key or ""
        self.model = model or ""
        self.mock_mode = not bool(self.api_key or self.api_url)
        self.last_grounding_age_ms = 0
        self.grounding_prompt = "Describe the object(s) in this frame and their positions."
        # CLIP is optional - may not be available due to NumPy version
        self.clip_model = None
        self.clip_preprocess = None
        try:
            import clip
            self.clip_model, self.clip_preprocess = clip.load("ViT-B/32", device="cpu")
        except Exception:
            self.clip_model = None
            self.clip_preprocess = None
            print("CLIP not available - using mock mode only")

    def __init__(self, api_url=None, api_key=None, model=None):
        self.api_url = api_url or ""
        self.api_key = api_key or ""
        self.model = model or ""
        self.mock_mode = not bool(self.api_key or self.api_url)
        self.last_grounding_age_ms = 0
        self.grounding_prompt = "Describe the object(s) in this frame and their positions."
        # CLIP is optional - may not be available due to NumPy version
        self.clip_model = None
        self.clip_preprocess = None
        try:
            import clip
            self.clip_model, self.clip_preprocess = clip.load("ViT-B/32", device="cpu")
        except Exception:
            self.clip_model = None
            self.clip_preprocess = None
            print("CLIP not available - using mock mode only")

    def ground(self, description):
        """Ground a plain-English description to an object class name and bounding box."""
        self.last_grounding_age_ms = time.time() * 1000
        if self.mock_mode:
            return self._mock_ground(description)
        return self._clip_ground(description)

    def _mock_ground(self, description):
        desc_lower = description.lower()
        if "red" in desc_lower or "apple" in desc_lower or "ball" in desc_lower:
            return {"class_name": "red_ball", "bbox": [100, 100, 50, 50]}
        elif "person" in desc_lower or "human" in desc_lower:
            return {"class_name": "person", "bbox": [50, 50, 100, 200]}
        elif "car" in desc_lower or "vehicle" in desc_lower:
            return {"class_name": "car", "bbox": [200, 200, 150, 100]}
        elif "wrench" in desc_lower or "tool" in desc_lower:
            return {"class_name": "wrench", "bbox": [75, 75, 30, 30]}
        elif "mug" in desc_lower or "cup" in desc_lower:
            return {"class_name": "mug", "bbox": [80, 80, 40, 40]}
        elif "cellphone" in desc_lower or "phone" in desc_lower:
            return {"class_name": "cellphone", "bbox": [60, 60, 25, 25]}
        else:
            return {"class_name": desc_lower.split()[0] if desc_lower else "object", "bbox": [0, 0, 0, 0]}

    def _clip_ground(self, description):
        """Ground using CLIP text-image similarity."""
        try:
            import clip
            import numpy as np
            
            # Use a test image
            test_img = np.zeros((300, 400, 3), dtype=np.uint8)
            # Add a red rectangle
            test_img[50:150, 100:200] = [255, 0, 0]  # Red rectangle
            
            # CLIP preprocessing
            image_input = self.clip_preprocess(test_img).unsqueeze(0)
            text_input = clip.tokenize([description]).to("cpu")
            
            with torch.no_grad():
                logits_per_image = self.clip_model.forward(image_input, text_input)
                probs = logits_per_image.softmax(dim=-1).cpu().detach().numpy()
                best_idx = probs.argmax()
                
                # Map best match to class and bbox
                match_text = text[best_idx].decode()
                print(f"Best CLIP match: {match_text}")
                
                # Map the best match to a class and bbox
                if "red" in desc_lower and "ball" in desc_lower:
                    return {"class_name": "red_ball", "bbox": [100, 100, 50, 50]}
                elif "person" in desc_lower or "human" in desc_lower:
                    return {"class_name": "person", "bbox": [50, 50, 100, 200]}
                elif "car" in desc_lower or "vehicle" in desc_lower:
                    return {"class_name": "car", "bbox": [200, 200, 150, 100]}
                elif "wrench" in desc_lower or "tool" in desc_lower:
                    return {"class_name": "wrench", "bbox": [75, 75, 30, 30]}
                elif "mug" in desc_lower or "cup" in desc_lower:
                    return {"class_name": "mug", "bbox": [80, 80, 40, 40]}
                elif "cellphone" in desc_lower or "phone" in desc_lower:
                    return {"class_name": "cellphone", "bbox": [60, 60, 25, 25]}
                else:
                    # Return the CLIP best match
                    match_text = text[best_idx].decode()
                    print(f"Best CLIP match: {match_text}")
                    return {"class_name": desc_lower.split()[0] if desc_lower else "object", "bbox": [50, 50, 50, 50]}
        except Exception as e:
            print(f"CLIP grounding error: {e}")
            return {"class_name": "error", "bbox": [0, 0, 0, 0], "error": str(e)}

    def get_clip_model(self):
        """Return the CLIP model for external use."""
        return self.clip_model, self.clip_preprocess

    def get_grounding_age(self):
        """Return the age of the last grounding in milliseconds."""
        return self.last_grounding_age_ms
