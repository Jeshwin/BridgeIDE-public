def print_relatively_prime_numbers(n):

    def gcd(a, b):
        while b != 0:
            a, b = b, a % b
        return a

    # Get all elements in the set
    rel_prime = []
    print(f"(Z/{n}Z)* = {{", end="")
    for i in range(1, n):
        if gcd(n, i) == 1:
            rel_prime.append(i)
            print(i, end="")
            if i < n - 1:
                print(", ", end="")
    print("}")

    # Print multiplication table
    print("\u250c" + "\u2500" * ((len(rel_prime)+1)*(len(str(n))+2)+1) + "\u2510")
    print("\u2502" + " " * (len(str(n))), " \u2502", end="")
    for i in rel_prime:
        print(" " * (len(str(n))-len(str(i))), i, end=" ")
    print("\u2502")
    inner_bar_len = (len(rel_prime))*(len(str(n))+2)
    print("\u2502" + "\u2500" * (len(str(n))+2) + "\u253C", end="")
    print("\u2500" * inner_bar_len + "\u2502")
    for i in rel_prime:
        print("\u2502" + " " * (len(str(n))-len(str(i))), i, "\u2502", end="")
        for j in rel_prime:
            m = i * j % n
            print(" " * (len(str(n)) - len(str(m))), m, end=" ")
        print("\u2502")
    print("\u2514" + "\u2500" * ((len(rel_prime)+1)*(len(str(n))+2)+1) + "\u2518")


print_relatively_prime_numbers(int(input("Enter an integer: ")))
