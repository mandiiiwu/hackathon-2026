"""
Tic Tac Toe Player
"""

import math
import copy

X = "X"
O = "O"
EMPTY = None

def initial_state():
    """
    Returns starting state of the board.
    """
    return [[EMPTY, EMPTY, EMPTY],
            [EMPTY, EMPTY, EMPTY],
            [EMPTY, EMPTY, EMPTY]]


def player(board):
    """
    Returns player who has the next turn on a board.
    """
    if sum(x.count(EMPTY) for x in board) < 9:
        x_count = str(board).count(X)
        o_count = str(board).count(O)
        if x_count > o_count:
            return O
        else:
            return X
    else:
        return X
    raise NotImplementedError


def actions(board):
    """
    Returns set of all possible actions (i, j) available on the board.
    """
    possible = set()
    for i in range(len(board)):
        for j in range(len(board[i])):
            if board[i][j] is None:
                possible.add(tuple((i, j)))
    return possible
    raise NotImplementedError


def result(board, action):
    """
    Returns the board that results from making move (i, j) on the board.
    """
    new_board = copy.deepcopy(board)
    possible = actions(board)
    current_player = player(board)

    if not(action in possible):
        print(action)
        raise Exception("Not a valid move")

    new_board[action[0]][action[1]] = current_player
    return new_board

    raise NotImplementedError


def winner(board):
    """
    Returns the winner of the game, if there is one.
    """
    if [X, X, X] in board:
        return X
    elif [O, O, O] in board:
        return O

    lst1 = []
    lst2 = []
    lst3 = []
    for i in board:
        lst1.append(i[0])
        lst2.append(i[1])
        lst3.append(i[2])
    if lst1 == [X, X, X] or lst2 == [X, X, X] or lst3 == [X, X, X]:
        return X
    elif lst1 == [O, O, O] or lst2 == [O, O, O] or lst3 == [O, O, O]:
        return O

    if list((board[0][0], board[1][1], board[2][2])) == [X, X, X]:
        return X
    elif list((board[0][0], board[1][1], board[2][2])) == [O, O, O]:
        return O
    elif list((board[0][2], board[1][1], board[2][0])) == [X, X, X]:
        return X
    elif list((board[0][2], board[1][1], board[2][0])) == [O, O, O]:
        return O
    else:
        return None
    raise NotImplementedError


def terminal(board):
    """
    Returns True if game is over, False otherwise.
    """
    if winner(board) is not None:
        return True
    elif sum(x.count(EMPTY) for x in board) == 0:
        return True
    else:
        return False
    raise NotImplementedError


def utility(board):
    """
    Returns 1 if X has won the game, -1 if O has won, 0 otherwise.
    """
    winning_player = winner(board)
    if winning_player == X:
        return 1
    elif winning_player == O:
        return -1
    else:
        return 0
    raise NotImplementedError


def minimax(board):
    """
    Returns the optimal action for the current player on the board.
    """
    current = player(board)
    if terminal(board):
        return None
    if current == X:
        value, action = max_value(board)
        return action
    elif current == O:
        value, action = min_value(board)
        return action
    raise NotImplementedError


def max_value(s):
    if terminal(s):
        return utility(s), None

    move1 = None
    v1 = -math.inf
    for action in actions(s):
        v2, move2 = min_value(result(s, action))
        if v2 > v1:
            v1 = v2
            move1 = action
            if v1 == 1:
                return v1, move1
    return v1, move1


def min_value(s):
    if terminal(s):
        return utility(s), None

    move1 = None
    v1 = math.inf
    for action in actions(s):
        v2, move2 = max_value(result(s, action))
        if v2 < v1:
            v1 = v2
            move1 = action
            if v1 == -1:
                return v1, move1
    return v1, move1
