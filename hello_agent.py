import argparse

def main():
    parser = argparse.ArgumentParser(description="A simple agent script to demonstrate command-line arguments.")
    parser.add_argument('--greet', action='store_true', help='Prints a greeting message.')

    args = parser.parse_args()

    if args.greet:
        print("Hello, Trae Agent World!")
    else:
        print("No greeting requested. Use --greet to see a message.")

if __name__ == "__main__":
    main()
