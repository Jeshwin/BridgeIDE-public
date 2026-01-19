import math

# ***** Pollard p-1 Factorization *****
n = int(input("Enter a number: "))
b = 2
f = n
while f == n:
    k = 2
    c = 3
    f = math.gcd(n, (b**k) - 1)
    while f == 1:
        f = math.gcd(n, pow(b, k, n) - 1)
        print(f"gcd({n}, {pow(b, k, n) - 1}) = {f}")
        k *= c
        c += 1
    print(f"Factor: {f}")
    if f == n:
        b += 1
    else:
        break
