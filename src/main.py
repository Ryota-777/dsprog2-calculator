import math
from dataclasses import field

import flet as ft


@ft.control
class CalcButton(ft.Button):
    expand: int = field(default_factory=lambda: 1)


@ft.control
class DigitButton(CalcButton):
    bgcolor: ft.Colors = ft.Colors.WHITE_24
    color: ft.Colors = ft.Colors.WHITE


@ft.control
class ActionButton(CalcButton):
    bgcolor: ft.Colors = ft.Colors.ORANGE
    color: ft.Colors = ft.Colors.WHITE


@ft.control
class ExtraActionButton(CalcButton):
    bgcolor: ft.Colors = ft.Colors.BLUE_GREY_100
    color: ft.Colors = ft.Colors.BLACK


# 科学計算用のボタン(色を変えて普通のボタンと区別する)
@ft.control
class ScientificButton(CalcButton):
    bgcolor: ft.Colors = ft.Colors.BLUE_GREY_700
    color: ft.Colors = ft.Colors.WHITE


# 1つの数字に対してすぐ計算するボタン(単項演算)
UNARY_OPERATIONS = ("sin", "cos", "tan", "log", "ln", "√", "x²", "1/x", "x!")
# 定数を入力するボタン
CONSTANTS = {"π": math.pi, "e": math.e}


@ft.control
class CalcApp(ft.Container):
    def init(self):
        self.reset()
        self.degree_mode = True  # True: 度(Deg) / False: ラジアン(Rad)
        self.width = 350
        self.bgcolor = ft.Colors.BLACK
        self.border_radius = ft.BorderRadius.all(20)
        self.padding = 20
        self.result = ft.Text(value="0", size=20, color=ft.Colors.WHITE)
        self.mode_text = ft.Text(value="Deg", size=12, color=ft.Colors.WHITE_54)

        # 科学計算モードの行(最初は非表示。「Sci」ボタンで表示を切り替える)
        self.scientific_rows = ft.Column(
            visible=False,
            controls=[
                ft.Row(
                    controls=[
                        ScientificButton(content="sin", on_click=self.button_clicked),
                        ScientificButton(content="cos", on_click=self.button_clicked),
                        ScientificButton(content="tan", on_click=self.button_clicked),
                        ScientificButton(content="Deg", on_click=self.button_clicked),
                    ]
                ),
                ft.Row(
                    controls=[
                        ScientificButton(content="log", on_click=self.button_clicked),
                        ScientificButton(content="ln", on_click=self.button_clicked),
                        ScientificButton(content="√", on_click=self.button_clicked),
                        ScientificButton(content="x²", on_click=self.button_clicked),
                    ]
                ),
                ft.Row(
                    controls=[
                        ScientificButton(content="xʸ", on_click=self.button_clicked),
                        ScientificButton(content="1/x", on_click=self.button_clicked),
                        ScientificButton(content="x!", on_click=self.button_clicked),
                        ScientificButton(content="π", on_click=self.button_clicked),
                    ]
                ),
            ],
        )

        self.content = ft.Column(
            controls=[
                ft.Row(
                    controls=[self.mode_text, self.result],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Row(
                    controls=[
                        ExtraActionButton(content="Sci", on_click=self.button_clicked),
                        ExtraActionButton(content="e", on_click=self.button_clicked),
                    ]
                ),
                self.scientific_rows,
                ft.Row(
                    controls=[
                        ExtraActionButton(content="AC", on_click=self.button_clicked),
                        ExtraActionButton(content="+/-", on_click=self.button_clicked),
                        ExtraActionButton(content="%", on_click=self.button_clicked),
                        ActionButton(content="/", on_click=self.button_clicked),
                    ]
                ),
                ft.Row(
                    controls=[
                        DigitButton(content="7", on_click=self.button_clicked),
                        DigitButton(content="8", on_click=self.button_clicked),
                        DigitButton(content="9", on_click=self.button_clicked),
                        ActionButton(content="*", on_click=self.button_clicked),
                    ]
                ),
                ft.Row(
                    controls=[
                        DigitButton(content="4", on_click=self.button_clicked),
                        DigitButton(content="5", on_click=self.button_clicked),
                        DigitButton(content="6", on_click=self.button_clicked),
                        ActionButton(content="-", on_click=self.button_clicked),
                    ]
                ),
                ft.Row(
                    controls=[
                        DigitButton(content="1", on_click=self.button_clicked),
                        DigitButton(content="2", on_click=self.button_clicked),
                        DigitButton(content="3", on_click=self.button_clicked),
                        ActionButton(content="+", on_click=self.button_clicked),
                    ]
                ),
                ft.Row(
                    controls=[
                        DigitButton(content="0", expand=2, on_click=self.button_clicked),
                        DigitButton(content=".", on_click=self.button_clicked),
                        ActionButton(content="=", on_click=self.button_clicked),
                    ]
                ),
            ]
        )

    def button_clicked(self, e):
        data = e.control.content
        print(f"Button clicked with data = {data}")

        if self.result.value == "Error" or data == "AC":
            self.result.value = "0"
            self.reset()

        elif data in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "."):
            if self.result.value == "0" or self.new_operand:
                self.result.value = data
                self.new_operand = False
            else:
                self.result.value = self.result.value + data

        elif data in ("+", "-", "*", "/", "xʸ"):
            self.result.value = self.calculate(
                self.operand1, float(self.result.value), self.operator
            )
            self.operator = data
            if self.result.value == "Error":
                self.operand1 = "0"
            else:
                self.operand1 = float(self.result.value)
            self.new_operand = True

        elif data == "=":
            self.result.value = self.calculate(
                self.operand1, float(self.result.value), self.operator
            )
            self.reset()

        elif data == "%":
            self.result.value = self.format_number(float(self.result.value) / 100)
            self.reset()

        elif data == "+/-":
            if float(self.result.value) > 0:
                self.result.value = "-" + str(self.result.value)
            elif float(self.result.value) < 0:
                self.result.value = str(
                    self.format_number(abs(float(self.result.value)))
                )

        # ---- ここから科学計算モード ----
        elif data == "Sci":
            # 科学計算の行を表示/非表示に切り替える
            self.scientific_rows.visible = not self.scientific_rows.visible

        elif data in ("Deg", "Rad"):
            # 角度の単位を切り替える(ボタンの表示も入れ替える)
            self.degree_mode = not self.degree_mode
            new_label = "Deg" if self.degree_mode else "Rad"
            e.control.content = new_label
            self.mode_text.value = new_label

        elif data in UNARY_OPERATIONS:
            self.result.value = self.calculate_unary(float(self.result.value), data)
            self.new_operand = True

        elif data in CONSTANTS:
            self.result.value = self.format_number(CONSTANTS[data])
            self.new_operand = True

        self.update()

    def format_number(self, num):
        # 0.1 + 0.2 = 0.30000000000000004 のような誤差を丸める
        num = round(num, 10)
        if num % 1 == 0:
            return int(num)
        else:
            return num

    def calculate(self, operand1, operand2, operator):
        try:
            if operator == "+":
                return self.format_number(operand1 + operand2)
            elif operator == "-":
                return self.format_number(operand1 - operand2)
            elif operator == "*":
                return self.format_number(operand1 * operand2)
            elif operator == "/":
                if operand2 == 0:
                    return "Error"
                return self.format_number(operand1 / operand2)
            elif operator == "xʸ":
                return self.format_number(operand1**operand2)
        except (OverflowError, ValueError, TypeError):
            # 大きすぎる数や、(-8)^0.5 のような複素数になる計算
            return "Error"

    def calculate_unary(self, x, operation):
        try:
            if operation in ("sin", "cos", "tan"):
                angle = math.radians(x) if self.degree_mode else x
                if operation == "sin":
                    value = math.sin(angle)
                elif operation == "cos":
                    value = math.cos(angle)
                else:
                    # tan(90°) などは定義されないのでエラーにする
                    if abs(round(math.cos(angle), 10)) == 0:
                        return "Error"
                    value = math.tan(angle)
            elif operation == "log":
                value = math.log10(x)
            elif operation == "ln":
                value = math.log(x)
            elif operation == "√":
                value = math.sqrt(x)
            elif operation == "x²":
                value = x**2
            elif operation == "1/x":
                value = 1 / x
            elif operation == "x!":
                # 階乗は0以上の整数だけ
                # 170!を超えると大きすぎて小数(float)で扱えないのでエラーにする
                if x < 0 or x % 1 != 0 or x > 170:
                    return "Error"
                value = math.factorial(int(x))
            return self.format_number(value)
        except (ValueError, ZeroDivisionError, OverflowError):
            # log(0)、√(-1)、1/0 など
            return "Error"

    def reset(self):
        self.operator = "+"
        self.operand1 = 0
        self.new_operand = True


def main(page: ft.Page):
    page.title = "Scientific Calculator"
    page.add(CalcApp())


ft.run(main)
