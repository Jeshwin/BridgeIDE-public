import sympy

p = int(input("Enter p: "))
g = int(input("Enter g: "))
b = int(input("Enter b: "))
A = int(input("Enter A: "))

# 1. Get B
B = g
for i in range(b):
    B = (B * g) % p
print(f"B = {B}")

# 2. Get A
a = sympy.ntheory.discrete_log(p, A, g)
print(f"a = {a}")
