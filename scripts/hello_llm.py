import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from backend.schemas.job_posting import JobPosting

JOB_DESCRIPTION = Path("data/job_descriptions/python_dev_5years.txt").read_text()

load_dotenv()

print("=== ANTHROPIC ===")
claude = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
reply = claude.messages.parse(
    model="claude-haiku-5-5",
    max_tokens=4096,
    messages=[
        {
            "role": "user",
            "content": f"Extract a structured job posting from this description:\n\n{JOB_DESCRIPTION}",
        }
    ],
    output_format=JobPosting,
)
print(reply.parsed_output.model_dump_json(indent=2))
