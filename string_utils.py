def reverse_string(s: str) -> str:
    """Buggy function: intended to reverse a string, but returns it as is."""
    return s[::-1]

# Hypothetical test case (cannot be run due to bash error)
if __name__ == "__main__":
    original = "hello"
    reversed_s = reverse_string(original)
    print(f"Original: {original}, Reversed (buggy): {reversed_s}") # Expected: olleh, Actual: hello
    