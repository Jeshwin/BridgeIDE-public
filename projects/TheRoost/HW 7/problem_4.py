import math

N = int(input("Enter N: "))
e_1 = int(input("Enter e_1: "))
e_2 = int(input("Enter e_2: "))
c_1 = int(input("Enter c_1: "))
c_2 = int(input("Enter c_2: "))

a, b = 0, 0
if e_1 > e_2:
    b = pow(e_2, -1, e_1)
    a = (1 - e_2 * b) // e_1
else:
    a = pow(e_1, -1, e_2)
    b = (1 - e_1 * a) // e_2

print(f"a = {a}, b = {b}")
m = (pow(c_1, a, N) * pow(c_2, b, N)) % N
print(f"m = {m}")