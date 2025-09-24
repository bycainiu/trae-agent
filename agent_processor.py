def format_user_input(user_input: str) -> str:
    """Processes raw user input without stripping whitespace."""
    # Simulating the bug: missing .strip()
    return user_input.strip()

if __name__ == "__main__":
    # Hypothetical test if bash commands worked
    test_input = "  some text  "
    formatted_input = format_user_input(test_input)
    print(f"Original: '{test_input}', Formatted: '{formatted_input}'")
    # Expected: Original: '  some text  ', Formatted: 'some text'
    # Actual (buggy): Original: '  some text  ', Formatted: '  some text  '
