import streamlit as st
import re
import os
import requests
import shutil
from pathlib import Path
import platform
import logging

# Configure logging
logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Configuration
REPO_ROOT = Path.cwd()  # Ensure running from repo root
REPO_HOOKS_DIR = REPO_ROOT / "repo-hooks"
VALID_JIRA_IDS_FILE = REPO_HOOKS_DIR / "valid_jira_ids.txt"
COMMIT_MSG_HOOK_PATH = REPO_ROOT / ".git/hooks/commit-msg"
COMMIT_MSG_TEMPLATE_PATH = REPO_HOOKS_DIR / "templates/commit-msg.template"
JIRA_API_URL = "https://your-jira-instance/rest/api/2/issue/{}"  # Update with your Jira URL
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN", "")  # Set in environment or .env file

# Ensure repo-hooks and templates directories exist
REPO_HOOKS_DIR.mkdir(parents=True, exist_ok=True)
(REPO_HOOKS_DIR / "templates").mkdir(parents=True, exist_ok=True)

# Default Bash commit-msg hook template
DEFAULT_BASH_HOOK_TEMPLATE = """#!/bin/bash

# Path to the commit message file
COMMIT_MSG_FILE="$1"

# Read the commit message
COMMIT_MSG=$(cat "$COMMIT_MSG_FILE")

# Define the Jira ID pattern
JIRA_PATTERN="{jira_pattern}"

# Path to the file containing valid Jira IDs
VALID_JIRA_IDS_FILE="{valid_jira_ids_file}"

# Check if the commit message starts with a valid Jira ID format
if ! echo "$COMMIT_MSG" | grep -qE "$JIRA_PATTERN"; then
  echo "Error: Commit message must start with a valid Jira ID (e.g., {jira_example})."
  exit 1
fi

# Extract the Jira ID from the commit message
JIRA_ID=$(echo "$COMMIT_MSG" | grep -oE "$JIRA_PATTERN" | head -n 1)

# Check if the valid Jira IDs file exists
if [ ! -f "$VALID_JIRA_IDS_FILE" ]; then
  echo "Error: Valid Jira IDs file ($VALID_JIRA_IDS_FILE) not found."
  exit 1
fi

# Check if the Jira ID is in the valid list
if ! grep -Fx "$JIRA_ID" "$VALID_JIRA_IDS_FILE" >/dev/null; then
  echo "Error: Jira ID $JIRA_ID is not in the list of valid Jira IDs."
  exit 1
fi

{extra_code}

exit 0
"""

# Functions
def load_jira_ids():
    try:
        if VALID_JIRA_IDS_FILE.exists():
            with VALID_JIRA_IDS_FILE.open('r', encoding='utf-8') as f:
                return [line.strip() for line in f if line.strip()]
        return []
    except Exception as e:
        logger.error(f"Error reading {VALID_JIRA_IDS_FILE}: {e}")
        st.error(f"Error reading {VALID_JIRA_IDS_FILE}: {e}")
        return []

def save_jira_ids(jira_ids):
    try:
        with VALID_JIRA_IDS_FILE.open('w', encoding='utf-8') as f:
            f.write('\n'.join(sorted(jira_ids)) + '\n')
        logger.info(f"Saved Jira IDs to {VALID_JIRA_IDS_FILE}")
    except Exception as e:
        logger.error(f"Error writing to {VALID_JIRA_IDS_FILE}: {e}")
        st.error(f"Error writing to {VALID_JIRA_IDS_FILE}: {e}")

def validate_jira_id_format(jira_id):
    jira_id = jira_id.strip()  # Remove leading/trailing whitespace
    logger.debug(f"Validating Jira ID: '{jira_id}'")
    if not jira_id:
        return False, "Jira ID cannot be empty."
    if not re.match(r'^[A-Z]+-[0-9]+$', jira_id):
        return False, f"Invalid Jira ID format: '{jira_id}'. Use e.g., PROJECT-123 (uppercase letters, hyphen, numbers)."
    return True, ""

def validate_jira_id_api(jira_id):
    if not JIRA_API_TOKEN or not JIRA_API_URL.startswith("https://"):
        logger.warning("Jira API not configured. Skipping API validation.")
        return True, ""
    try:
        url = JIRA_API_URL.format(jira_id)
        headers = {"Authorization": f"Bearer {JIRA_API_TOKEN}"}
        response = requests.get(url, headers=headers, timeout=5)
        logger.debug(f"Jira API response for {jira_id}: {response.status_code}")
        if response.status_code != 200:
            return False, f"Jira ID {jira_id} does not exist in Jira."
        return True, ""
    except requests.RequestException as e:
        logger.warning(f"Jira API request failed for {jira_id}: {e}")
        return True, "Jira API request failed. Skipping API validation."

def create_commit_msg_hook(jira_pattern, valid_jira_ids_file, jira_example, extra_code):
    try:
        # Use forward slashes for Git Bash compatibility
        valid_jira_ids_file = str(Path(valid_jira_ids_file).as_posix())
        hook_content = DEFAULT_BASH_HOOK_TEMPLATE.format(
            jira_pattern=jira_pattern,
            valid_jira_ids_file=valid_jira_ids_file,
            jira_example=jira_example,
            extra_code=extra_code
        )
        # Save template
        with COMMIT_MSG_TEMPLATE_PATH.open('w', encoding='utf-8') as f:
            f.write(hook_content)
        
        # Copy to .git/hooks/
        COMMIT_MSG_HOOK_PATH.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(COMMIT_MSG_TEMPLATE_PATH, COMMIT_MSG_HOOK_PATH)
        
        # Ensure Unix line endings and executable (Windows may ignore chmod)
        with COMMIT_MSG_HOOK_PATH.open('r', encoding='utf-8') as f:
            content = f.read()
        with COMMIT_MSG_HOOK_PATH.open('w', encoding='utf-8', newline='\n') as f:
            f.write(content)
        if platform.system() != "Windows":
            os.chmod(COMMIT_MSG_HOOK_PATH, 0o755)
        logger.info(f"Created commit-msg hook at {COMMIT_MSG_HOOK_PATH}")
        return True, "Commit-msg hook created/updated successfully."
    except Exception as e:
        logger.error(f"Error creating commit-msg hook: {e}")
        return False, f"Error creating commit-msg hook: {e}"

def load_hook_content():
    try:
        if COMMIT_MSG_HOOK_PATH.exists():
            with COMMIT_MSG_HOOK_PATH.open('r', encoding='utf-8') as f:
                return f.read()
        return ""
    except Exception as e:
        logger.error(f"Error reading commit-msg hook: {e}")
        return ""

# Streamlit UI
st.title("Jira ID and Git Hook Configuration")

# Tabs
tab1, tab2 = st.tabs(["Manage Jira IDs", "Manage Git Hook"])

with tab1:
    st.subheader("Manage Valid Jira IDs")
    jira_id = st.text_input("Enter Jira ID (e.g., PROJECT-123):")
    use_jira_api = st.checkbox("Validate Jira ID with Jira API", value=False, help="Requires JIRA_API_TOKEN environment variable.")

    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("Add Jira ID"):
            logger.debug(f"Attempting to add Jira ID: '{jira_id}'")
            valid, message = validate_jira_id_format(jira_id)
            if not valid:
                st.error(message)
            else:
                jira_ids = load_jira_ids()
                if jira_id in jira_ids:
                    st.error(f"Jira ID {jira_id} already exists.")
                else:
                    if use_jira_api:
                        api_valid, api_message = validate_jira_id_api(jira_id)
                        if not api_valid:
                            st.error(api_message)
                            logger.error(api_message)
                        else:
                            jira_ids.append(jira_id)
                            save_jira_ids(jira_ids)
                            st.success(f"Jira ID {jira_id} added.")
                    else:
                        jira_ids.append(jira_id)
                        save_jira_ids(jira_ids)
                        st.success(f"Jira ID {jira_id} added.")

    with col2:
        if st.button("Remove Jira ID"):
            jira_ids = load_jira_ids()
            if jira_id not in jira_ids:
                st.error(f"Jira ID {jira_id} not found.")
            else:
                jira_ids.remove(jira_id)
                save_jira_ids(jira_ids)
                st.success(f"Jira ID {jira_id} removed.")

    with col3:
        if st.button("List Jira IDs"):
            jira_ids = load_jira_ids()
            if not jira_ids:
                st.write("No Jira IDs found.")
            else:
                st.write("Valid Jira IDs:")
                for jid in jira_ids:
                    st.write(f"- {jid}")

    # Display current list
    st.subheader("Current Jira IDs")
    jira_ids = load_jira_ids()
    if not jira_ids:
        st.write("No Jira IDs.")
    else:
        for jid in jira_ids:
            st.write(jid)

with tab2:
    st.subheader("Manage Git Hook")
    st.write("Configure and create the commit-msg hook (Bash for Git Bash).")

    with st.form("hook_form"):
        jira_pattern = st.text_input("Jira ID Pattern (regex)", value="^[A-Z]+-[0-9]+")
        jira_example = st.text_input("Jira ID Example", value="PROJECT-123")
        valid_jira_ids_file = st.text_input("Valid Jira IDs File Path", value="repo-hooks/valid_jira_ids.txt")
        extra_code = st.text_area("Extra Hook Code (e.g., additional validation)", value="", height=100, help="Optional Bash code to add before the exit statement.")
        submit_button = st.form_submit_button("Create/Update commit-msg Hook")

        if submit_button:
            success, message = create_commit_msg_hook(jira_pattern, valid_jira_ids_file, jira_example, extra_code)
            if success:
                st.success(message)
            else:
                st.error(message)

    # Display hook status
    st.subheader("Current commit-msg Hook")
    hook_content = load_hook_content()
    if hook_content:
        st.write("Status: commit-msg hook is installed.")
        st.code(hook_content, language="bash")
    else:
        st.write("Status: commit-msg hook is not installed.")

# Instructions
st.sidebar.header("Setup Instructions (Windows)")
st.sidebar.markdown("""
1. Install **Git for Windows** (includes Git Bash): [Download](https://git-scm.com/download/win).
2. Install **Python 3.8+**: [Download](https://www.python.org/downloads/windows/).
3. Install dependencies:
   ```bash
   pip install streamlit requests""")
st.sidebar.markdown("""
4. Set up your **JIRA_API_TOKEN** environment variable (optional for API validation).
5. Run the app:
    ```bash 
    streamlit run repo-hooks/configure_jira_ids.py
    ```
6. Open the app in your browser (default: http://localhost:8501).
7. Follow the instructions to manage Jira IDs and configure the commit-msg hook.
""")
st.sidebar.markdown("""
**Note:** Ensure you run this script from the root of your repository.
""")    
# End of Streamlit app
