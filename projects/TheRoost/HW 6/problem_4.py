import math


def babystep_giantstep(g, p, h):
    # Step 1: Compute n
    n = 1 + math.floor(math.sqrt(p))
    print(f"n = 1 + sqrt({p}) = {n}")

    # Step 2: create babystep and giantstep lists
    baby = [pow(g, i, p) for i in range(n + 1)]
    giant = [(h * pow(g, -1 * i * n, p) % p) for i in range(n + 1)]
    print(f"baby: {baby}")
    print(f"giant: {giant}")

    # Step 3: Find a match
    # Naive approach: Linear search
    for i in range(n + 1):
        for j in range(n + 1):
            if baby[i] == giant[j]:
                print(
                    f"Found match {baby[i]} == {giant[j]} at i={i} and j={j}")
                # Step 4: Solve DLP
                x = i + j * n
                print(f"x = {i} + {j} * {n} = {x}")
                break

    # Check
    print(f"Check: {g}^{x} (mod {p}) = {pow(g, x, p)} = h = {h}")

print("***** Shank's Babystep Giantstep Algorithm *****")

p = int(input("Enter p: "))
g = int(input("Enter g: "))
h = int(input("Enter h: "))
print(f"Finding x s.t. {g}^x = {h} (mod {p})")
babystep_giantstep(g, p, h)
