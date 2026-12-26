"""Check the offline lessons and branch points independently of learner data."""
from backend.curriculum import CAPSTONES, STAGES, TASKS


def test_plan_structure():
    projects = {stage['id']: stage['project'] for stage in STAGES}
    assert set(projects.values()) == {'exam', 'food', 'oss', 'capstone', 'career'}
    assert len({task['id'] for task in TASKS}) == len(TASKS)
    assert all(task['project'] == projects[task['stage']] for task in TASKS)
    assert all(task['minutes'] > 0 for task in TASKS)
    assert {f'A{i:02}' for i in range(1, 13)} <= {t['id'] for t in TASKS}


def test_offline_material_and_defense():
    for task in TASKS:
        assert task['question'].endswith('？'), task['id']
        assert len(task['steps']) >= 3 and len(task['criteria']) >= 3
        assert task['skills'] and task['keywords']
        assert all(value.strip() for key in ('steps', 'criteria', 'skills', 'keywords') for value in task[key])
        assert all(part in task['lesson'] for part in ('核心思路', '关键流程', '参考片段', '容易踩的坑', 'https://'))
        assert task['lesson'].count('```') == 4


def test_capstone_choices_have_specific_exercises():
    assert len({candidate['name'] for candidate in CAPSTONES}) >= 5
    after_selection = {task['id'] for task in TASKS if task['project'] == 'capstone'} - {'D01'}
    for candidate in CAPSTONES:
        assert set(candidate['practice']) == after_selection
        assert candidate['brief'] and candidate['skills']
        assert all(candidate['practice'].values())

