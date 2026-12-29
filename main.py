def tabla(n: int, hasta: int = 10) -> list[str]:
    return [f"{n} x {i} = {n * i}" for i in range(1, hasta + 1)]


if __name__ == "__main__":
    print("\n".join(tabla(5)))
