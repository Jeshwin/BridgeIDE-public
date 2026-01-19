import os
import math
import sympy

def main():
    try:
        homework_number = int(input("Enter homework number: "))
        problem_number = int(input("Enter problem number: "))

        file_path = f'HW {homework_number}/problem_{problem_number}.py'

        if os.path.exists(file_path):
            with open(file_path) as f:
                code = compile(f.read(), file_path, 'exec')
                exec(code)
        else:
            print(f"No file found at {file_path}")
    except ValueError:
        print("Invalid input for homework or problem number")


if __name__ == "__main__":
    main()
