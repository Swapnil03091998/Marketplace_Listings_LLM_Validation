import os
import json
import re
import logging
import time
import uuid
from typing import Dict, Optional

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field, validator
import uvicorn
import google.generativeai as genai

# ----------------- Configuration -----------------
API_KEY = os.getenv("GEMINI_API_KEY")
if not API_KEY:
    raise ValueError("GEMINI_API_KEY environment variable is required")

genai.configure(api_key=API_KEY)

# Load prompt
try:
    with open("marketplace_validator_prompt.txt", "r") as f:
        BASE_PROMPT = f.read()
except FileNotFoundError:
    raise FileNotFoundError("marketplace_validator_prompt.txt file is required")

# ----------------- Simple Logging -----------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - [%(request_id)s] - %(message)s"
)
logger = logging.getLogger("marketplace-validator")

class RequestFilter(logging.Filter):
    def filter(self, record):
        if not hasattr(record, 'request_id'):
            record.request_id = 'N/A'
        return True

logger.addFilter(RequestFilter())

# ----------------- Input/Output Models -----------------
class ListingInput(BaseModel):
    listing_text: str = Field(..., min_length=20, max_length=5000)
    
    @validator('listing_text')
    def validate_content(cls, v):
        if not v.strip():
            raise ValueError("listing_text cannot be empty")
        if len(v.split()) < 8:
            raise ValueError("listing_text must contain at least 8 words")
        return v.strip()

class ValidationResponse(BaseModel):
    request_id: str
    is_compliant: bool
    violations: list = []
    suggestions: list = []
    revised_listing: Optional[str] = None
    processing_time: float

# ----------------- Core Service -----------------
def call_gemini_with_retries(prompt: str, request_id: str, max_retries: int = 3) -> str:
    """Call Gemini with simple retry logic"""
    model = genai.GenerativeModel("models/gemini-2.5-flash")
    
    for attempt in range(max_retries):
        try:
            logger.info(f"Calling Gemini (attempt {attempt + 1})", extra={'request_id': request_id})
            response = model.generate_content(prompt)
            
            if response and response.text:
                return response.text.strip()
            else:
                raise Exception("Empty response from Gemini")
                
        except Exception as e:
            logger.warning(f"Attempt {attempt + 1} failed: {e}", extra={'request_id': request_id})
            if attempt == max_retries - 1:
                raise
            time.sleep(2 ** attempt)  # Simple backoff: 1s, 2s, 4s

def parse_llm_response(raw_text: str, request_id: str) -> Dict:
    """Parse LLM response with fallback"""
    # Clean markdown
    if "```json" in raw_text:
        raw_text = re.sub(r"```json\s*", "", raw_text)
        raw_text = re.sub(r"\s*```", "", raw_text)
    
    try:
        result = json.loads(raw_text)
        # Ensure required fields exist
        if 'is_compliant' not in result:
            result['is_compliant'] = False
        if 'violations' not in result:
            result['violations'] = []
        if 'suggestions' not in result:
            result['suggestions'] = []
        return result
        
    except json.JSONDecodeError:
        logger.error(f"Failed to parse JSON: {raw_text[:200]}...", extra={'request_id': request_id})
        # Return fallback response instead of crashing
        return {
            "is_compliant": False,
            "violations": ["Could not process validation - please try again"],
            "suggestions": ["Ensure your listing contains clear terms and proper formatting"],
            "revised_listing": None
        }

# ----------------- FastAPI App -----------------
app = FastAPI(title="Marketplace Validator API", version="1.0.0")

@app.middleware("http")
async def add_request_id(request: Request, call_next):
    """Add request ID and timing"""
    request_id = str(uuid.uuid4())[:8]
    request.state.request_id = request_id
    
    start_time = time.time()
    response = await call_next(request)
    processing_time = time.time() - start_time
    
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Processing-Time"] = f"{processing_time:.2f}s"
    
    return response

# ----------------- Endpoints -----------------
@app.get("/health")
async def health_check():
    """Simple health check"""
    try:
        # Quick test of Gemini API
        model = genai.GenerativeModel("models/gemini-2.5-flash")
        test_response = model.generate_content("Hello")
        
        if test_response and test_response.text:
            return {"status": "healthy", "gemini_api": "connected"}
        else:
            raise Exception("No response from Gemini")
            
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(status_code=503, detail="Service unavailable")

@app.post("/validate", response_model=ValidationResponse)
async def validate_listing(listing: ListingInput, request: Request):
    """Validate credit card listing"""
    request_id = request.state.request_id
    start_time = time.time()
    
    logger.info(f"Validating listing ({len(listing.listing_text)} chars)", 
               extra={'request_id': request_id})
    
    # Build prompt
    prompt = (
        BASE_PROMPT.replace("{{ listing }}", listing.listing_text) +
        """
        
Return ONLY valid JSON in this format:
{
    "is_compliant": true/false,
    "violations": ["violation1", "violation2"],
    "suggestions": ["suggestion1", "suggestion2"],
    "revised_listing": "improved version or null"
}
"""
    )
    
    try:
        # Call LLM with retries
        raw_response = call_gemini_with_retries(prompt, request_id)
        
        # Parse response
        result = parse_llm_response(raw_response, request_id)
        
        processing_time = time.time() - start_time
        
        logger.info(f"Validation completed - Compliant: {result['is_compliant']}", 
                   extra={'request_id': request_id})
        
        return ValidationResponse(
            request_id=request_id,
            is_compliant=result['is_compliant'],
            violations=result['violations'],
            suggestions=result['suggestions'],
            revised_listing=result.get('revised_listing'),
            processing_time=round(processing_time, 2)
        )
        
    except Exception as e:
        processing_time = time.time() - start_time
        logger.error(f"Validation failed: {e}", extra={'request_id': request_id})
        raise HTTPException(
            status_code=500, 
            detail=f"Validation failed: {str(e)}"
        )

# ----------------- Run -----------------
if __name__ == "__main__":
    logger.info("Starting Marketplace Validator API")
    uvicorn.run(app, host="0.0.0.0", port=8000)