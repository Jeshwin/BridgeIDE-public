import math

N = int(input("Enter N: "))
e = int(input("Enter e: "))
c = int(input("Enter c: "))

factor_upper_bound = math.floor(math.sqrt(N))

p, q = 0, 0
for f in range(2, factor_upper_bound + 1):
    if N % f == 0:
        print(f"Found factor p = {f}")
        p = f
        q = N // p
        break

phi = (p - 1) * (q - 1)
print(f"phi({N}) = {p - 1} * {q - 1} = {phi}")

d = pow(e, -1, phi)
print(f"d = {d}")

m = pow(c, d, N)
print(f"m = {m}")
