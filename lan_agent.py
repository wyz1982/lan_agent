#!/usr/bin/env python3

import os
import sys
import logging

from config import *
from tools import (
    DeviceRegistry,
    WakeOnLanTool,
    PortMappingTool,
    NetworkScanTool,
    SpeedTestTool,
    DeviceManagementTool,
    SystemTool,
    CpolarTool,
    MihomoTool,
    NginxTool,
    DnsTool,
    FirewallTool,
    ServiceTool,
    LuckyTool,
    ConfigVersionTool,
    CommandTool,
)
from core import LLMClient, LanAgent, MemoryManager, KnowledgeManager


def setup_logging():
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    logging.basicConfig(
        level=LOG_LEVEL,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(LOG_FILE),
            logging.StreamHandler()
        ]
    )


def main():
    setup_logging()
    logger = logging.getLogger("lan_agent")

    if not LLM_API_KEY:
        logger.error("请设置 OPENAI_API_KEY 环境变量")
        print("错误：请设置 OPENAI_API_KEY 环境变量")
        print("export OPENAI_API_KEY='your-api-key'")
        sys.exit(1)

    device_registry = DeviceRegistry(DEVICE_DB)
    memory_manager = MemoryManager(MEMORY_DB, max_context_tokens=MAX_CONTEXT_TOKENS)
    knowledge_manager = KnowledgeManager(KNOWLEDGE_DB)
    knowledge_manager.init_default_commands()

    tools = [
        WakeOnLanTool(device_registry),
        PortMappingTool(),
        NetworkScanTool(),
        SpeedTestTool(),
        DeviceManagementTool(device_registry),
        SystemTool(),
        CpolarTool(),
        MihomoTool(),
        NginxTool(),
        DnsTool(),
        FirewallTool(),
        ServiceTool(),
        LuckyTool(),
        ConfigVersionTool(),
        CommandTool(),
    ]

    llm_client = LLMClient(LLM_API_KEY, LLM_BASE_URL, LLM_MODEL)
    agent = LanAgent(llm_client, tools, memory_manager=memory_manager, knowledge_manager=knowledge_manager, max_steps=MAX_STEPS)

    logger.info(f"LanAgent 启动成功 (工具数: {len(tools)}, 知识库: {KNOWLEDGE_DB})")
    print("欢迎使用 LanAgent 智能局域网管理助手")
    print("输入 'exit' 或 'quit' 退出")
    print("输入 'help' 查看帮助")
    print("输入 'sessions' 查看历史会话")
    print("输入 'session <id>' 切换到指定会话")
    print("-" * 50)

    while True:
        try:
            user_input = input("> ").strip()

            if user_input.lower() in ['exit', 'quit']:
                print("再见！")
                break

            if user_input.lower() == 'help':
                print_help(tools)
                continue

            if user_input.lower() == 'sessions':
                sessions = memory_manager.list_sessions()
                if sessions:
                    print("历史会话列表:")
                    for sid in sessions:
                        count = len(memory_manager.get_session(sid))
                        print(f"  [{sid}] ({count} 条消息)")
                else:
                    print("暂无历史会话")
                continue

            if user_input.lower().startswith('session '):
                sid = user_input[len('session '):].strip()
                if sid:
                    agent.load_session(sid)
                    print(f"已切换到会话: {sid}")
                    continue
                else:
                    print("用法: session <会话ID>")
                    continue

            if not user_input:
                continue

            agent.reset()
            response = agent.chat(user_input)
            print(f"\n{response}\n")

        except KeyboardInterrupt:
            print("\n再见！")
            break
        except Exception as e:
            logger.error(f"执行错误: {e}")
            print(f"错误: {e}")


def print_help(tools=None):
    print("\n可用命令：")
    print("  <自然语言>    直接输入你的需求，AI 将调用相应工具")
    print("  sessions      查看历史会话列表")
    print("  session <id>  切换到指定会话")
    print("  help          显示此帮助")
    print("  exit / quit   退出程序")

    if tools:
        print(f"\n已加载工具 ({len(tools)} 个):")
        for t in tools:
            print(f"  {t.name:20s} {t.description}")

    print()


if __name__ == "__main__":
    main()
