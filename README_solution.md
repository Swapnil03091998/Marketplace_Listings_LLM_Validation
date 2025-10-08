# Marketplace Validator API

This project provides a FastAPI-based API service for validating credit card marketplace listings using Google Gemini (Generative AI).  

It accepts raw text input and returns structured JSON containing:
- is_compliant: Boolean flag if the listing is compliant
- violations: List of compliance issues
- suggestions: Recommended fixes
- revised_listing: AI-generated compliant rewrite
- request_id: Unique identifier for traceability
- processing_time: Time taken to process the request

-------------------------------------------------
Main File (main.py)

The main.py file implements:
1. Configuration with API key from GEMINI_API_KEY.
2. Input validation using Pydantic (minimum length, word count).
3. Request ID middleware for traceability.
4. Structured logging with request IDs.
5. Retry logic with exponential backoff for Gemini API calls.
6. Health check endpoint (/health) to test connectivity with Gemini API.
7. Core validation endpoint (/validate) that builds prompts, calls Gemini, parses JSON, and returns structured output.

-------------------------------------------------
How to Run

1. Install dependencies:
   pip install -r requirements.txt

2. Set your Gemini API key:
   macOS/Linux:
   export GEMINI_API_KEY="your_api_key_here"

   Windows (PowerShell):
   set GEMINI_API_KEY=your_api_key_here

3. Start the FastAPI server:
   python main.py

The API will run at:
http://0.0.0.0:8000

Docs are available at:
http://0.0.0.0:8000/docs

-------------------------------------------------
Test with curl

Health check:
   curl http://localhost:8000/health

Validate a listing from a .txt file:
   curl -X POST "http://localhost:8000/validate" \
     -H "Content-Type: application/json" \
     -d "{\"listing_text\": \"$(cat listing_01.txt | tr '\n' ' ' | sed 's/\"/\\\\\"/g')\"}"

Replace `listing_01.txt` with the filename of the listing you want to validate.

Example JSON response:
   {
     "request_id": "f8a2c1d3",
     "is_compliant": false,
     "violations": ["..."],
     "suggestions": ["..."],
     "revised_listing": "...",
     "processing_time": 1.42
   }

-------------------------------------------------
Assumptions & Open Questions

1. Assumptions
   - Listings are provided as plain text (no HTML or structured fields).
   - Compliance rules are captured primarily via the LLM prompt (no external compliance dataset).
   - LLM responses can always be coerced into valid JSON after cleanup.
   - GEMINI_API_KEY is available as an environment variable.
   - Only English-language listings are expected in current scope.

2. Open Questions
   - Should compliance rules be explicitly codified (e.g., regex/business rules) rather than relying solely on LLM output?
   - How should we handle multilingual listings if submitted?
   - How to handle listings with non-standard formatting (tables, bullet points, images) in the future?
   - Is there a maximum response time requirement for SLA compliance?

-------------------------------------------------
Next Steps

1. Dockerization
   - Create a Dockerfile to containerize the FastAPI service.
   - Add docker-compose for environment and dependency management.

2. Streamlit Frontend
   - Build a simple web UI to paste listings.
   - Display violations, suggestions, and revised listings interactively.

3. Prompt Refinement
   - Improve marketplace_validator_prompt.txt for stricter compliance.
   - Add contextual examples and formatting constraints.

4. Regex Validation
   - Post-process model output using regex (e.g., APR %, fees).
   - Ensure structured numeric and financial field validation.

5. Cross-validation with Multiple LLMs
   - Compare outputs from Gemini, GPT, Claude, etc.
   - Use majority voting or scoring to improve robustness.
