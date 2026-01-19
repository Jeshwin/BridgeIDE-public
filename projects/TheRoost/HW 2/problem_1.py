print("---EUCLIDEAN ALGORITHM---")
x = int(input("Enter the first number: "))
y = int(input("Enter the second number: "))


def gcd(a, b):
    while b != 0:
        print(f"{a} = {a//b} * {b} + {a%b}")
        a, b = b, a % b
    print(f"Stopping. gcd is {a}")


gcd(max(x, y), min(x, y))
