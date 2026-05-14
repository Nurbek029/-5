"""
Расширенный компилятор псевдокода на кириллице
Поддерживает: Python, JavaScript, массивы, веб-интерфейс
"""

import re
import json
import sys
import argparse
from typing import List, Dict, Any, Optional
import webbrowser
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
import os

# ===================== ЛЕКСЕР =====================

TOKEN_SPEC = [
    ("NUMBER", r"\d+(?:\.\d+)?"),  # Только положительные числа
    ("STRING", r'"[^"]*"'),
    ("ID", r"[а-яА-Яa-zA-Z_][а-яА-Яa-zA-Z0-9_]*"),
    ("COMPARE", r"[<>]=?|==|!="),
    ("OP", r"[+\-*/]"),
    ("ASSIGN", r"="),
    ("LPAREN", r"\("),
    ("RPAREN", r"\)"),
    ("LBRACKET", r"\["),
    ("RBRACKET", r"\]"),
    ("COMMA", r","),
    ("NEWLINE", r"\n"),
    ("SKIP", r"[ \t\r]+"),
]

KEYWORDS = {
    "переменная", "если", "то", "иначе", "конец",
    "цикл", "пока", "от", "до",
    "вывести", "ввести",
    "функция", "вернуть",
    "массив", "размер", "добавить", "удалить"
}

class Lexer:
    def __init__(self, code):
        self.code = code
        
    def tokenize(self):
        tokens = []
        lines = self.code.split('\n')
        
        for line_num, line in enumerate(lines, 1):
            pos = 0
            while pos < len(line):
                matched = False
                for name, pattern in TOKEN_SPEC:
                    regex = re.compile(pattern)
                    match = regex.match(line, pos)
                    if match:
                        text = match.group(0)
                        
                        if name != "SKIP":
                            if name == "ID" and text in KEYWORDS:
                                tokens.append((text, text, line_num))
                            elif name == "NUMBER":
                                value = int(text) if '.' not in text else float(text)
                                tokens.append((name, value, line_num))
                            elif name == "STRING":
                                tokens.append((name, text.strip('"'), line_num))
                            else:
                                tokens.append((name, text, line_num))
                        
                        pos = match.end(0)
                        matched = True
                        break
                
                if not matched:
                    raise SyntaxError(f"Лексическая ошибка на строке {line_num}")
            
            if line_num < len(lines):
                tokens.append(("NEWLINE", "\n", line_num))
        
        return tokens


# ===================== AST =====================

class ASTNode:
    pass

class Program(ASTNode):
    def __init__(self, body): self.body = body

class VarAssign(ASTNode):
    def __init__(self, name, value): self.name = name; self.value = value

class ArrayDecl(ASTNode):
    def __init__(self, name, size=None, values=None): 
        self.name = name; self.size = size; self.values = values

class ArrayAccess(ASTNode):
    def __init__(self, name, index): self.name = name; self.index = index

class ArrayMethod(ASTNode):
    def __init__(self, name, method, args=None): 
        self.name = name; self.method = method; self.args = args or []

class Print(ASTNode):
    def __init__(self, value): self.value = value

class Input(ASTNode):
    def __init__(self, var_name): self.var_name = var_name

class If(ASTNode):
    def __init__(self, condition, then_body, else_body):
        self.condition = condition; self.then_body = then_body; self.else_body = else_body

class While(ASTNode):
    def __init__(self, condition, body): self.condition = condition; self.body = body

class For(ASTNode):
    def __init__(self, var, start, end, body):
        self.var = var; self.start = start; self.end = end; self.body = body

class Function(ASTNode):
    def __init__(self, name, params, body): self.name = name; self.params = params; self.body = body

class Return(ASTNode):
    def __init__(self, value): self.value = value

class BinaryOp(ASTNode):
    def __init__(self, left, op, right): self.left = left; self.op = op; self.right = right

class Number(ASTNode):
    def __init__(self, value): self.value = value

class String(ASTNode):
    def __init__(self, value): self.value = value

class Variable(ASTNode):
    def __init__(self, name): self.name = name

class FunctionCall(ASTNode):
    def __init__(self, name, args): self.name = name; self.args = args


# ===================== ПАРСЕР =====================

class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def is_unary_minus(self):
        """Проверяет, является ли текущий минус унарным"""
        token = self.current()
        if not token or not (token[0] == "OP" and token[1] == "-"):
            return False
        
        # Проверяем предыдущий токен
        if self.pos == 0:
            return True  # Минус в начале выражения
        
        # Смотрим на предыдущий токен
        prev_token = self.tokens[self.pos - 1]
        
        # Если перед минусом был оператор, открывающая скобка, запятая или начало выражения
        if prev_token[0] in ["OP", "LPAREN", "COMMA", "ASSIGN", "COMPARE"]:
            return True
        
        # Если перед минусом было начало строки
        if prev_token[0] == "NEWLINE":
            return True
        
        return False    

    def current(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None
    
    def match(self, expected_type):
        token = self.current()
        if token and token[0] == expected_type:
            self.pos += 1
            return token
        return None
    
    def expect(self, expected_type):
        token = self.current()
        if token and token[0] == expected_type:
            self.pos += 1
            return token
        raise SyntaxError(f"Ожидался {expected_type}, получен {token[0] if token else 'EOF'}")
    
    def parse(self):
        statements = []
        while self.current():
            if self.current()[0] == "NEWLINE":
                self.match("NEWLINE")
                continue
            
            stmt = self.parse_statement()
            if stmt:
                statements.append(stmt)
        
        return Program(statements)
    
    def parse_statement(self):
        token = self.current()
        if not token:
            return None
        
        if token[0] == "переменная":
            return self.parse_var_decl()
        elif token[0] == "массив":
            return self.parse_array_decl()
        elif token[0] == "если":
            return self.parse_if()
        elif token[0] == "цикл":
            return self.parse_loop()
        elif token[0] == "вывести":
            return self.parse_print()
        elif token[0] == "ввести":
            return self.parse_input()
        elif token[0] == "функция":
            return self.parse_function()
        elif token[0] == "вернуть":
            return self.parse_return()
        elif token[0] == "ID":
            name = token[1]
            self.match("ID")
            
            # Проверка на вызов функции
            if self.current() and self.current()[0] == "LPAREN":
                return self.parse_function_call(name)
            
            # Проверка на доступ к элементу массива
            if self.current() and self.current()[0] == "LBRACKET":
                index = self.parse_array_index()
                self.expect("ASSIGN")
                value = self.parse_expression()
                return ("array_assign", name, index, value)
            
            self.expect("ASSIGN")
            value = self.parse_expression()
            return VarAssign(name, value)
        
        return None
    
    def parse_array_decl(self):
        """Парсит объявление массива: массив имя = [значения] или массив имя размер = N"""
        self.expect("массив")
        name = self.expect("ID")[1]
        
        # Массив с указанием размера: массив имя размер = N
        if self.current() and self.current()[0] == "размер":
            self.match("размер")
            self.expect("ASSIGN")
            size = self.parse_expression()
            return ArrayDecl(name, size=size)
        
        # Массив с инициализацией: массив имя = [1, 2, 3]
        self.expect("ASSIGN")
        self.expect("LBRACKET")
        values = []
        if self.current() and self.current()[0] != "RBRACKET":
            values.append(self.parse_expression())
            while self.current() and self.current()[0] == "COMMA":
                self.match("COMMA")
                values.append(self.parse_expression())
        self.expect("RBRACKET")
        return ArrayDecl(name, values=values)
    
    def parse_array_index(self):
        """Парсит индекс массива: [индекс]"""
        self.expect("LBRACKET")
        index = self.parse_expression()
        self.expect("RBRACKET")
        return index
    
    def parse_array_method(self, name):
        """Парсит методы массива: имя.добавить(значение) или имя.удалить(индекс)"""
        self.expect(".")
        method = self.expect("ID")[1]
        self.expect("LPAREN")
        args = []
        if self.current() and self.current()[0] != "RPAREN":
            args.append(self.parse_expression())
            while self.current() and self.current()[0] == "COMMA":
                self.match("COMMA")
                args.append(self.parse_expression())
        self.expect("RPAREN")
        return ArrayMethod(name, method, args)
    
    def parse_var_decl(self):
        self.expect("переменная")
        var_name = self.expect("ID")[1]
        self.expect("ASSIGN")
        value = self.parse_expression()
        return VarAssign(var_name, value)
    
    def parse_print(self):
        self.expect("вывести")
        self.expect("LPAREN")
        value = self.parse_expression()
        self.expect("RPAREN")
        return Print(value)
    
    def parse_input(self):
        self.expect("ввести")
        self.expect("LPAREN")
        var_name = self.expect("ID")[1]
        self.expect("RPAREN")
        return Input(var_name)
    
    def parse_if(self):
        self.expect("если")
        self.expect("LPAREN")
        condition = self.parse_expression()
        self.expect("RPAREN")
        self.expect("то")
        
        while self.current() and self.current()[0] == "NEWLINE":
            self.match("NEWLINE")
        
        then_body = []
        while self.current() and self.current()[0] not in ["иначе", "конец"]:
            stmt = self.parse_statement()
            if stmt:
                then_body.append(stmt)
            while self.current() and self.current()[0] == "NEWLINE":
                self.match("NEWLINE")
        
        else_body = []
        if self.current() and self.current()[0] == "иначе":
            self.match("иначе")
            while self.current() and self.current()[0] == "NEWLINE":
                self.match("NEWLINE")
            
            while self.current() and self.current()[0] != "конец":
                stmt = self.parse_statement()
                if stmt:
                    else_body.append(stmt)
                while self.current() and self.current()[0] == "NEWLINE":
                    self.match("NEWLINE")
        
        self.expect("конец")
        return If(condition, then_body, else_body)
    
    def parse_loop(self):
        self.expect("цикл")
        
        if self.current()[0] == "от":
            self.match("от")
            var_name = self.expect("ID")[1]
            self.expect("ASSIGN")
            start = self.parse_expression()
            self.expect("до")
            end = self.parse_expression()
            
            while self.current() and self.current()[0] == "NEWLINE":
                self.match("NEWLINE")
            
            body = []
            while self.current() and self.current()[0] != "конец":
                stmt = self.parse_statement()
                if stmt:
                    body.append(stmt)
                while self.current() and self.current()[0] == "NEWLINE":
                    self.match("NEWLINE")
            
            self.expect("конец")
            return For(var_name, start, end, body)
        
        elif self.current()[0] == "пока":
            self.match("пока")
            self.expect("LPAREN")
            condition = self.parse_expression()
            self.expect("RPAREN")
            
            while self.current() and self.current()[0] == "NEWLINE":
                self.match("NEWLINE")
            
            body = []
            while self.current() and self.current()[0] != "конец":
                stmt = self.parse_statement()
                if stmt:
                    body.append(stmt)
                while self.current() and self.current()[0] == "NEWLINE":
                    self.match("NEWLINE")
            
            self.expect("конец")
            return While(condition, body)
        
        raise SyntaxError("Ожидалось 'от' или 'пока'")
    
    def parse_function(self):
        self.expect("функция")
        func_name = self.expect("ID")[1]
        self.expect("LPAREN")
        
        params = []
        if self.current() and self.current()[0] != "RPAREN":
            params.append(self.expect("ID")[1])
            while self.current() and self.current()[0] == "COMMA":
                self.match("COMMA")
                params.append(self.expect("ID")[1])
        
        self.expect("RPAREN")
        
        while self.current() and self.current()[0] == "NEWLINE":
            self.match("NEWLINE")
        
        body = []
        while self.current() and self.current()[0] != "конец":
            stmt = self.parse_statement()
            if stmt:
                body.append(stmt)
            while self.current() and self.current()[0] == "NEWLINE":
                self.match("NEWLINE")
        
        self.expect("конец")
        return Function(func_name, params, body)
    
    def parse_return(self):
        self.expect("вернуть")
        value = self.parse_expression()
        return Return(value)
    
    def parse_function_call(self, name):
        self.expect("LPAREN")
        args = []
        if self.current() and self.current()[0] != "RPAREN":
            args.append(self.parse_expression())
            while self.current() and self.current()[0] == "COMMA":
                self.match("COMMA")
                args.append(self.parse_expression())
        self.expect("RPAREN")
        return FunctionCall(name, args)
    
    def parse_expression(self):
        return self.parse_comparison()
    
    def parse_comparison(self):
        left = self.parse_additive()
        while self.current() and self.current()[0] == "COMPARE":
            op = self.current()[1]
            self.match("COMPARE")
            right = self.parse_additive()
            left = BinaryOp(left, op, right)
        return left
    
    def parse_additive(self):
        left = self.parse_multiplicative()
        while self.current() and self.current()[0] == "OP" and self.current()[1] in ('+', '-'):
            op = self.current()[1]
            self.match("OP")
            right = self.parse_multiplicative()
            left = BinaryOp(left, op, right)
        return left
    
    def parse_multiplicative(self):
        left = self.parse_primary()
        while self.current() and self.current()[0] == "OP" and self.current()[1] in ('*', '/'):
            op = self.current()[1]
            self.match("OP")
            right = self.parse_primary()
            left = BinaryOp(left, op, right)
        return left
    
    def parse_primary(self):
        token = self.current()
        
        # Обработка унарного минуса
        if self.is_unary_minus():
            self.match("OP")  # Пропускаем минус
            expr = self.parse_primary()
            # Создаем узел: 0 - expr
            return BinaryOp(Number(0), "-", expr)
        
        if token[0] == "NUMBER":
            self.match("NUMBER")
            return Number(token[1])
        
        elif token[0] == "STRING":
            self.match("STRING")
            return String(token[1])
        
        elif token[0] == "ID":
            name = token[1]
            self.match("ID")
            
            # Вызов функции
            if self.current() and self.current()[0] == "LPAREN":
                return self.parse_function_call(name)
            
            # Метод массива
            if self.current() and self.current()[0] == ".":
                return self.parse_array_method(name)
            
            # Доступ к элементу массива
            if self.current() and self.current()[0] == "LBRACKET":
                index = self.parse_array_index()
                return ArrayAccess(name, index)
            
            return Variable(name)
        
        elif token[0] == "LPAREN":
            self.match("LPAREN")
            expr = self.parse_expression()
            self.expect("RPAREN")
            return expr
        
        raise SyntaxError(f"Неожиданный токен в выражении: {token}")

# ===================== ГЕНЕРАТОРЫ КОДА =====================

class BaseGenerator:
    def __init__(self):
        self.code = []
        self.indent = 0
    
    def emit(self, line):
        self.code.append("    " * self.indent + line)
    
    def generate(self, node):
        self.gen_node(node)
        return "\n".join(self.code)
    
    def gen_node(self, node):
        raise NotImplementedError


class PythonGenerator(BaseGenerator):
    def gen_node(self, node):
        if isinstance(node, Program):
            for stmt in node.body:
                self.gen_node(stmt)
        
        elif isinstance(node, VarAssign):
            self.emit(f"{node.name} = {self.gen_expr(node.value)}")
        
        elif isinstance(node, ArrayDecl):
            if node.size is not None:
                self.emit(f"{node.name} = [0] * {self.gen_expr(node.size)}")
            else:
                values = ", ".join(self.gen_expr(v) for v in node.values)
                self.emit(f"{node.name} = [{values}]")
        
        elif isinstance(node, ArrayAccess):
            return f"{node.name}[{self.gen_expr(node.index)}]"
        
        elif isinstance(node, ArrayMethod):
            if node.method == "добавить":
                return f"{node.name}.append({self.gen_expr(node.args[0])})"
            elif node.method == "удалить":
                return f"del {node.name}[{self.gen_expr(node.args[0])}]"
            return f"{node.name}.{node.method}({', '.join(self.gen_expr(a) for a in node.args)})"
        
        elif isinstance(node, Print):
            self.emit(f"print({self.gen_expr(node.value)})")
        
        elif isinstance(node, Input):
            self.emit(f"{node.var_name} = input()")
            self.emit(f"if {node.var_name}.replace('.', '').replace('-', '').isdigit():")
            self.indent += 1
            self.emit(f"{node.var_name} = float({node.var_name}) if '.' in {node.var_name} else int({node.var_name})")
            self.indent -= 1
        
        elif isinstance(node, If):
            self.emit(f"if {self.gen_expr(node.condition)}:")
            self.indent += 1
            for stmt in node.then_body:
                self.gen_node(stmt)
            self.indent -= 1
            if node.else_body:
                self.emit("else:")
                self.indent += 1
                for stmt in node.else_body:
                    self.gen_node(stmt)
                self.indent -= 1
        
        elif isinstance(node, While):
            self.emit(f"while {self.gen_expr(node.condition)}:")
            self.indent += 1
            for stmt in node.body:
                self.gen_node(stmt)
            self.indent -= 1
        
        elif isinstance(node, For):
            self.emit(f"for {node.var} in range({self.gen_expr(node.start)}, {self.gen_expr(node.end)} + 1):")
            self.indent += 1
            for stmt in node.body:
                self.gen_node(stmt)
            self.indent -= 1
        
        elif isinstance(node, Function):
            params = ", ".join(node.params)
            self.emit(f"def {node.name}({params}):")
            self.indent += 1
            for stmt in node.body:
                self.gen_node(stmt)
            self.indent -= 1
            self.emit("")
        
        elif isinstance(node, Return):
            self.emit(f"return {self.gen_expr(node.value)}")
        
        elif isinstance(node, BinaryOp):
            return self.gen_binary_op(node)
        
        elif isinstance(node, FunctionCall):
            return self.gen_function_call(node)
    
    def gen_binary_op(self, node):
        left = self.gen_expr(node.left)
        right = self.gen_expr(node.right)
        op = node.op
        
        # Оптимизация для унарного минуса (0 - x)
        if isinstance(node.left, Number) and node.left.value == 0 and op == '-':
            return f"-{right}"
        
        if op == "=":
            op = "=="
        
        if op == '+':
            if isinstance(node.left, String) or isinstance(node.right, String):
                return f"str({left}) + str({right})"
        return f"({left} {op} {right})"

    def gen_function_call(self, node):
        args = ", ".join(self.gen_expr(arg) for arg in node.args)
        return f"{node.name}({args})"
    
    def gen_expr(self, expr):
        if isinstance(expr, Number):
            return str(expr.value)
        elif isinstance(expr, String):
            return f'"{expr.value}"'
        elif isinstance(expr, Variable):
            return expr.name
        elif isinstance(expr, ArrayAccess):
            return f"{expr.name}[{self.gen_expr(expr.index)}]"
        elif isinstance(expr, ArrayMethod):
            if expr.method == "добавить":
                return f"{expr.name}.append({self.gen_expr(expr.args[0])})"
            return f"{expr.name}.{expr.method}({', '.join(self.gen_expr(a) for a in expr.args)})"
        elif isinstance(expr, BinaryOp):
            return self.gen_binary_op(expr)
        elif isinstance(expr, FunctionCall):
            return self.gen_function_call(expr)
        return str(expr)


class JavaScriptGenerator(BaseGenerator):
    def gen_node(self, node):
        if isinstance(node, Program):
            self.emit("// Сгенерировано компилятором псевдокода")
            self.emit("")
            for stmt in node.body:
                self.gen_node(stmt)
        
        elif isinstance(node, VarAssign):
            self.emit(f"let {node.name} = {self.gen_expr(node.value)};")
        
        elif isinstance(node, ArrayDecl):
            if node.size is not None:
                self.emit(f"let {node.name} = new Array({self.gen_expr(node.size)}).fill(0);")
            else:
                values = ", ".join(self.gen_expr(v) for v in node.values)
                self.emit(f"let {node.name} = [{values}];")
        
        elif isinstance(node, ArrayAccess):
            return f"{node.name}[{self.gen_expr(node.index)}]"
        
        elif isinstance(node, ArrayMethod):
            if node.method == "добавить":
                return f"{node.name}.push({self.gen_expr(node.args[0])})"
            elif node.method == "удалить":
                return f"{node.name}.splice({self.gen_expr(node.args[0])}, 1)"
            return f"{node.name}.{node.method}({', '.join(self.gen_expr(a) for a in node.args)})"
        
        elif isinstance(node, Print):
            self.emit(f"console.log({self.gen_expr(node.value)});")
        
        elif isinstance(node, Input):
            self.emit(f"{node.var_name} = prompt();")
            self.emit(f"if (!isNaN({node.var_name})) {node.var_name} = Number({node.var_name});")
        
        elif isinstance(node, If):
            self.emit(f"if ({self.gen_expr(node.condition)}) {{")
            self.indent += 1
            for stmt in node.then_body:
                self.gen_node(stmt)
            self.indent -= 1
            self.emit("}")
            if node.else_body:
                self.emit("else {")
                self.indent += 1
                for stmt in node.else_body:
                    self.gen_node(stmt)
                self.indent -= 1
                self.emit("}")
        
        elif isinstance(node, While):
            self.emit(f"while ({self.gen_expr(node.condition)}) {{")
            self.indent += 1
            for stmt in node.body:
                self.gen_node(stmt)
            self.indent -= 1
            self.emit("}")
        
        elif isinstance(node, For):
            self.emit(f"for (let {node.var} = {self.gen_expr(node.start)}; {node.var} <= {self.gen_expr(node.end)}; {node.var}++) {{")
            self.indent += 1
            for stmt in node.body:
                self.gen_node(stmt)
            self.indent -= 1
            self.emit("}")
        
        elif isinstance(node, Function):
            params = ", ".join(node.params)
            self.emit(f"function {node.name}({params}) {{")
            self.indent += 1
            for stmt in node.body:
                self.gen_node(stmt)
            self.indent -= 1
            self.emit("}")
            self.emit("")
        
        elif isinstance(node, Return):
            self.emit(f"return {self.gen_expr(node.value)};")
        
        elif isinstance(node, BinaryOp):
            return self.gen_binary_op(node)
        
        elif isinstance(node, FunctionCall):
            return self.gen_function_call(node)
    
    def gen_binary_op(self, node):
        left = self.gen_expr(node.left)
        right = self.gen_expr(node.right)
        op = node.op
        
        # Оптимизация для унарного минуса (0 - x)
        if isinstance(node.left, Number) and node.left.value == 0 and op == '-':
            return f"-{right}"
        
        if op == "=":
            op = "==="
        
        if op == '+':
            if isinstance(node.left, String) or isinstance(node.right, String):
                return f"String({left}) + String({right})"
        return f"({left} {op} {right})"
    def gen_function_call(self, node):
        args = ", ".join(self.gen_expr(arg) for arg in node.args)
        return f"{node.name}({args})"
    
    def gen_expr(self, expr):
        if isinstance(expr, Number):
            return str(expr.value)
        elif isinstance(expr, String):
            return f'"{expr.value}"'
        elif isinstance(expr, Variable):
            return expr.name
        elif isinstance(expr, ArrayAccess):
            return f"{expr.name}[{self.gen_expr(expr.index)}]"
        elif isinstance(expr, ArrayMethod):
            if expr.method == "добавить":
                return f"{expr.name}.push({self.gen_expr(expr.args[0])})"
            return f"{expr.name}.{expr.method}({', '.join(self.gen_expr(a) for a in expr.args)})"
        elif isinstance(expr, BinaryOp):
            return self.gen_binary_op(expr)
        elif isinstance(expr, FunctionCall):
            return self.gen_function_call(expr)
        return str(expr)


# ===================== ВЕБ-ИНТЕРФЕЙС =====================

WEB_UI = """
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Компилятор псевдокода на кириллице</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        
        .container {
            max-width: 1400px;
            margin: 0 auto;
        }
        
        h1 {
            color: white;
            text-align: center;
            margin-bottom: 20px;
            font-size: 2.5em;
            text-shadow: 2px 2px 4px rgba(0,0,0,0.2);
        }
        
        .description {
            background: rgba(255,255,255,0.9);
            padding: 15px;
            border-radius: 10px;
            margin-bottom: 20px;
            text-align: center;
        }
        
        .main-panel {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 20px;
            margin-bottom: 20px;
        }
        
        .panel {
            background: white;
            border-radius: 10px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.2);
            overflow: hidden;
        }
        
        .panel-header {
            background: #4a5568;
            color: white;
            padding: 12px 20px;
            font-weight: bold;
            font-size: 1.1em;
        }
        
        textarea {
            width: 100%;
            height: 500px;
            padding: 15px;
            font-family: 'Courier New', monospace;
            font-size: 14px;
            border: none;
            resize: vertical;
        }
        
        textarea:focus {
            outline: none;
        }
        
        .controls {
            display: flex;
            gap: 10px;
            margin-bottom: 20px;
            flex-wrap: wrap;
        }
        
        button, select {
            padding: 12px 24px;
            font-size: 16px;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-weight: bold;
            transition: all 0.3s;
        }
        
        button {
            background: #48bb78;
            color: white;
        }
        
        button:hover {
            background: #38a169;
            transform: translateY(-2px);
        }
        
        .copy-btn {
            background: #4299e1;
        }
        
        .copy-btn:hover {
            background: #3182ce;
        }
        
        .clear-btn {
            background: #e53e3e;
        }
        
        .clear-btn:hover {
            background: #c53030;
        }
        
        select {
            background: white;
            border: 2px solid #4a5568;
        }
        
        .examples {
            background: white;
            border-radius: 10px;
            padding: 15px;
            margin-top: 20px;
        }
        
        .examples h3 {
            margin-bottom: 10px;
            color: #4a5568;
        }
        
        .example-buttons {
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
        }
        
        .example-btn {
            background: #edf2f7;
            color: #4a5568;
            padding: 8px 16px;
            font-size: 14px;
        }
        
        .example-btn:hover {
            background: #e2e8f0;
        }
        
        .status {
            padding: 10px;
            border-radius: 8px;
            margin-top: 10px;
        }
        
        .status.success {
            background: #c6f6d5;
            color: #22543d;
        }
        
        .status.error {
            background: #fed7d7;
            color: #742a2a;
        }
        
        @media (max-width: 768px) {
            .main-panel {
                grid-template-columns: 1fr;
            }
            
            button, select {
                padding: 8px 16px;
                font-size: 14px;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>🦀 Компилятор псевдокода на кириллице</h1>
        
        <div class="description">
            <strong>Язык псевдокода:</strong> переменная, если/иначе, цикл (пока/от-до), 
            функции, массивы, ввести/вывести | 
            <strong>Поддерживаемые языки:</strong> Python, JavaScript
        </div>
        
        <div class="controls">
            <select id="targetLang">
                <option value="python">🐍 Python</option>
                <option value="javascript">🌐 JavaScript</option>
            </select>
            <button onclick="compile()">🔨 Компилировать</button>
            <button onclick="copyOutput()" class="copy-btn">📋 Копировать результат</button>
            <button onclick="clearAll()" class="clear-btn">🗑️ Очистить</button>
        </div>
        
        <div class="main-panel">
            <div class="panel">
                <div class="panel-header">📝 Псевдокод (вход)</div>
                <textarea id="inputCode" placeholder="Введите ваш псевдокод здесь..."></textarea>
            </div>
            <div class="panel">
                <div class="panel-header">💻 Сгенерированный код (выход)</div>
                <textarea id="outputCode" readonly placeholder="Результат компиляции будет здесь..."></textarea>
            </div>
        </div>
        
        <div class="examples">
            <h3>📚 Примеры для быстрого старта:</h3>
            <div class="example-buttons">
                <button class="example-btn" onclick="loadExample('simple')">Простой пример</button>
                <button class="example-btn" onclick="loadExample('array')">Массивы</button>
                <button class="example-btn" onclick="loadExample('functions')">Функции</button>
                <button class="example-btn" onclick="loadExample('loops')">Циклы</button>
                <button class="example-btn" onclick="loadExample('conditions')">Условия</button>
            </div>
        </div>
        
        <div id="status"></div>
    </div>
    
    <script>
        const examples = {
            simple: `переменная имя = "Мир"
вывести("Привет, " + имя)

переменная число = 42
вывести("Ответ: " + число)`,
            
            array: `массив числа = [1, 2, 3, 4, 5]
вывести("Первый элемент: " + числа[0])

числа.добавить(6)
вывести("После добавления: " + числа)

цикл от i = 0 до 4
    вывести(числа[i])
конец

массив пустой размер = 10
пустой[0] = 100
вывести(пустой[0])`,
            
            functions: `функция факториал(n)
    если (n <= 1) то
        вернуть 1
    иначе
        вернуть n * факториал(n - 1)
    конец
конец

переменная результат = факториал(5)
вывести("Факториал 5 = " + результат)`,
            
            loops: `переменная сумма = 0

цикл от i = 1 до 10
    сумма = сумма + i
конец
вывести("Сумма 1..10 = " + сумма)

переменная счетчик = 1
цикл пока (счетчик <= 5)
    вывести("Итерация: " + счетчик)
    счетчик = счетчик + 1
конец`,
            
            conditions: `переменная оценка = 85

если (оценка >= 90) то
    вывести("Отлично!")
иначе
    если (оценка >= 70) то
        вывести("Хорошо")
    иначе
        вывести("Нужно подтянуть")
    конец
конец`
        };
        
        function loadExample(type) {
            document.getElementById('inputCode').value = examples[type];
            compile();
        }
        
        async function compile() {
            const inputCode = document.getElementById('inputCode').value;
            const targetLang = document.getElementById('targetLang').value;
            const statusDiv = document.getElementById('status');
            
            if (!inputCode.trim()) {
                statusDiv.innerHTML = '<div class="status error">⚠️ Введите код для компиляции</div>';
                return;
            }
            
            statusDiv.innerHTML = '<div class="status">⏳ Компиляция...</div>';
            
            try {
                const response = await fetch('/compile', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        code: inputCode,
                        language: targetLang
                    })
                });
                
                const data = await response.json();
                
                if (data.success) {
                    document.getElementById('outputCode').value = data.code;
                    statusDiv.innerHTML = '<div class="status success">✅ Компиляция успешна!</div>';
                } else {
                    statusDiv.innerHTML = `<div class="status error">❌ Ошибка: ${data.error}</div>`;
                }
            } catch (error) {
                statusDiv.innerHTML = `<div class="status error">❌ Ошибка соединения: ${error.message}</div>`;
            }
        }
        
        function copyOutput() {
            const output = document.getElementById('outputCode');
            output.select();
            document.execCommand('copy');
            
            const statusDiv = document.getElementById('status');
            statusDiv.innerHTML = '<div class="status success">📋 Код скопирован в буфер обмена!</div>';
            setTimeout(() => {
                if (statusDiv.innerHTML.includes('скопирован')) {
                    statusDiv.innerHTML = '';
                }
            }, 2000);
        }
        
        function clearAll() {
            document.getElementById('inputCode').value = '';
            document.getElementById('outputCode').value = '';
            document.getElementById('status').innerHTML = '';
        }
        
        // Загружаем пример по умолчанию
        loadExample('simple');
    </script>
</body>
</html>
"""


class WebHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(WEB_UI.encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()
    
    def do_POST(self):
        if self.path == '/compile':
            content_length = int(self.headers['Content-Length'])
            post_data = self.receive().decode('utf-8')
            data = json.loads(post_data)
            
            code = data.get('code', '')
            language = data.get('language', 'python')
            
            try:
                # Компилируем
                lexer = Lexer(code)
                tokens = lexer.tokenize()
                parser = Parser(tokens)
                ast = parser.parse()
                
                if language == 'python':
                    generator = PythonGenerator()
                else:
                    generator = JavaScriptGenerator()
                
                output_code = generator.generate(ast)
                
                response = json.dumps({'success': True, 'code': output_code})
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(response.encode('utf-8'))
            except Exception as e:
                response = json.dumps({'success': False, 'error': str(e)})
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(response.encode('utf-8'))
    
    def receive(self):
        return self.rfile.read(int(self.headers['Content-Length']))
    
    def log_message(self, format, *args):
        pass


def start_web_server(port=8080):
    server = HTTPServer(('localhost', port), WebHandler)
    print(f"\n🌐 Веб-интерфейс запущен: http://localhost:{port}")
    print("Нажмите Ctrl+C для остановки сервера\n")
    webbrowser.open(f'http://localhost:{port}')
    server.serve_forever()


# ===================== ОСНОВНОЙ МОДУЛЬ =====================

def compile_file(filename, output_file=None, target_lang='python'):
    with open(filename, 'r', encoding='utf-8') as f:
        code = f.read()
    
    return compile_code(code, target_lang, output_file)


def compile_code(code, target_lang='python', output_file=None):
    print("1. Лексический анализ...")
    lexer = Lexer(code)
    tokens = lexer.tokenize()
    print(f"   Найдено токенов: {len(tokens)}")
    
    print("2. Синтаксический анализ...")
    parser = Parser(tokens)
    ast = parser.parse()
    print("   AST построен успешно")
    
    print(f"3. Генерация кода ({target_lang})...")
    if target_lang == 'python':
        generator = PythonGenerator()
    elif target_lang == 'javascript':
        generator = JavaScriptGenerator()
    else:
        raise ValueError(f"Неподдерживаемый язык: {target_lang}")
    
    generated_code = generator.generate(ast)
    
    if output_file:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(generated_code)
        print(f"   Код сохранен в {output_file}")
    
    return generated_code


def main():
    parser = argparse.ArgumentParser(description='Компилятор псевдокода на кириллице')
    parser.add_argument('input', nargs='?', help='Входной файл')
    parser.add_argument('-o', '--output', help='Выходной файл')
    parser.add_argument('-l', '--language', choices=['python', 'javascript'], 
                       default='python', help='Целевой язык (по умолчанию: python)')
    parser.add_argument('-w', '--web', action='store_true', help='Запустить веб-интерфейс')
    parser.add_argument('-e', '--execute', help='Выполнить код напрямую')
    
    args = parser.parse_args()
    
    if args.web:
        start_web_server()
    elif args.execute:
        result = compile_code(args.execute, args.language, args.output)
        print("\n=== Сгенерированный код ===")
        print(result)
    elif args.input:
        result = compile_file(args.input, args.output, args.language)
        if not args.output:
            print("\n=== Сгенерированный код ===")
            print(result)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()