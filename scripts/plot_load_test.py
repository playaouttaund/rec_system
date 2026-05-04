import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import os


def plot_load_test_results():
    """Строит график перцентилей времени отклика из CSV Locust."""
    stats_file = 'load_test_results_stats.csv'
    
    if not os.path.exists(stats_file):
        print(f"Файл с результатами '{stats_file}' не найден.")
        print("Нагрузочное тестирование не выполнено: отсутствует файл статистики Locust.")
        return

    print(f"Чтение данных из '{stats_file}'...")
    df = pd.read_csv(stats_file)

    # Оставляем endpoint-строки, исключая сводную строку Aggregated.
    df_endpoints = df[df['Name'] != 'Aggregated'].copy()
    
    if df_endpoints.empty:
        print("В файле с результатами нет данных по эндпоинтам.")
        return
    
    # Нормализуем подписи endpoint-ов для оси X.
    df_endpoints['Short Name'] = df_endpoints['Name'].apply(
        lambda x: x.split('/')[-1].replace('{user_id}', 'Recs').replace('{item_id}', 'Similar')
    )
    df_endpoints = df_endpoints.set_index('Short Name')
    
    # Построение графика времени отклика.
    print("Создание графика времени отклика...")
    
    # Набор отображаемых перцентилей.
    response_time_metrics = {
        'Медиана (50%)': df_endpoints['50%'],
        '90-й перцентиль': df_endpoints['90%'],
        '95-й перцентиль': df_endpoints['95%']
    }
    
    # Параметры сгруппированной диаграммы.
    x = np.arange(len(df_endpoints.index))  # Позиции групп.
    width = 0.25  # Ширина столбца.
    multiplier = -1  # Стартовый сдвиг для центрирования групп.

    fig, ax = plt.subplots(figsize=(12, 8))
    
    colors = ['#3498db', '#f1c40f', '#e74c3c']

    for i, (attribute, measurement) in enumerate(response_time_metrics.items()):
        offset = width * multiplier
        rects = ax.bar(x + offset, measurement, width, label=attribute, color=colors[i], alpha=0.9)
        ax.bar_label(rects, padding=3, fmt='%.0f', fontsize=10)
        multiplier += 1

    # Настройка осей, заголовка и легенды.
    ax.set_ylabel('Время отклика (мс)', fontsize=12)
    ax.set_title('Анализ времени отклика API по перцентилям', fontsize=16, fontweight='bold')
    ax.set_xticks(x, df_endpoints.index)
    ax.legend(loc='upper left', fontsize=11)
    ax.grid(axis='y', linestyle='--', alpha=0.7)
    
    # Скрываем второстепенные рамки.
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)

    fig.tight_layout()
    
    # Сохранение графика.
    output_filename = 'load_test_response_time.png'
    plt.savefig(output_filename)
    
    print(f"График времени отклика успешно сохранен в файл '{output_filename}'")


if __name__ == "__main__":
    plot_load_test_results()
