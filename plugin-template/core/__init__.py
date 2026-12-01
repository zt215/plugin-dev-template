# -*- coding: utf-8 -*-
"""插件的业务逻辑包。

放这里的东西要满足两条：
  1. 纯 Python —— 不 import PySide6/PyQt/tkinter，不弹对话框，不依赖桌面环境；
  2. 不碰 Flask —— 不 import request/session，这样同一份逻辑能拿去写命令行、跑测试。
"""
