print("---REPEATED-SQUARING---")
base = int(input("Enter the base: "))
exponent = int(input("Enter the exponent: "))
modulus = int(input("Enter the modulus: "))


def repeated_squaring(base, exponent, modulus):
    result = 1
    base = base % modulus
    while exponent > 0 and base != 1:
        if exponent % 2 == 1:
            print(f"{result} * {base} (mod {modulus}) = {result * base % modulus}")
            result = (result * base) % modulus
        exponent = exponent // 2
        base = (base * base) % modulus
    return result


print(repeated_squaring(base, exponent, modulus))